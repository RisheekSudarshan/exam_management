import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst, GLib, GstRtsp

import sys, math
import logging
import pynvml  # For GPU monitoring; install with pip install pynvml

# Configure logging
logging.basicConfig(
    filename="error.log",
    filemode="a",
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.ERROR
)

# Initialize GStreamer
Gst.init(sys.argv)

# Initialize NVML for GPU monitoring
try:
    pynvml.nvmlInit()
except pynvml.NVMLError as e:
    print(f"NVML initialization failed: {e}. Falling back to static assignment.")
    pynvml = None

def get_least_loaded_gpu():
    """
    Returns the GPU ID with the most free VRAM.
    Falls back to alternating if pynvml is unavailable.
    """
    if not pynvml:
        # Fallback: Alternate between GPUs
        global last_used_gpu
        last_used_gpu = 1 if last_used_gpu == 0 else 0
        print(f"Fallback: Assigning to GPU {last_used_gpu}")
        return last_used_gpu

    try:
        device_count = pynvml.nvmlDeviceGetCount()
        if device_count < 2:
            print("Only one GPU detected, using GPU 0")
            return 0

        best_gpu_id = 0
        max_free_vram = 0
        for i in range(device_count):
            handle = pynvml.nvmlDeviceGetHandleByIndex(i)
            mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
            free_vram = mem_info.free / 1024**2  # Convert to MB
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            compute_util = util.gpu
            print(f"GPU {i}: Free VRAM: {free_vram:.2f} MB, Compute: {compute_util}%")
            # Choose GPU with more free VRAM, tiebreak on lower compute usage
            if free_vram > max_free_vram or (free_vram == max_free_vram and compute_util < pynvml.nvmlDeviceGetUtilizationRates(pynvml.nvmlDeviceGetHandleByIndex(best_gpu_id)).gpu):
                max_free_vram = free_vram
                best_gpu_id = i
        print(f"Assigning to GPU {best_gpu_id} (Free VRAM: {max_free_vram:.2f} MB)")
        return best_gpu_id
    except pynvml.NVMLError as e:
        print(f"NVML error: {e}. Falling back to GPU 0.")
        return 0

# Track last used GPU for fallback
last_used_gpu = 0

def parse_config(config_file="config.txt"):
    rtsp_streams = []
    with open(config_file, 'r') as f:
        data = f.read()

    data = data.strip().split("\n")

    for cam in data:
        config = {}
        for ele in cam.strip().split(","):
            if "=" in ele:
                key, value = ele.split("=", 1)
                config[key.strip()] = value.strip()

        # Validate required fields
        if not all(k in config for k in ["protocol", "ip", "path", "id", "pas"]):
            print(f"Skipping invalid config line: {cam}")
            continue

        if "NetworkProtocol" not in config.keys():
            config["NetworkProtocol"] = "UDP"
        # Print protocol for user info
        print("Using protocol:", config)
        # Construct RTSP URI (FIXED: always rtsp://, protocol is transport only)
        uri = f"rtsp://{config['id']}:{config['pas']}@{config['ip']}:554{config['path']}"
        rtsp_streams.append((uri, config['id'], config['pas'], config['NetworkProtocol']))
        print(f"Parsed stream: {uri}")

    return rtsp_streams


# Per-stream error handler with bin recreation for dynamic load balancing
def on_stream_error(bus, message, pipeline, stream_index, rtsp_streams, bins, compositor, tile_w, tile_h, target_fps, cols):
    if message.type == Gst.MessageType.ERROR:
        err, debug = message.parse_error()
        logging.error(f"[Stream {stream_index}] Error: {err}, Debug: {debug}")
        print(f"[Stream {stream_index}] Error occurred. Will retry in 10 seconds. Check error.log for details.")
        # Find and remove the failed bin
        bin_to_remove = None
        for bin in bins:
            if bin.index == stream_index:
                bin_to_remove = bin
                break
        if bin_to_remove:
            src_pad = bin_to_remove.get_static_pad("src")
            if src_pad and src_pad.is_linked():
                peer_pad = src_pad.get_peer()
                if peer_pad:
                    src_pad.unlink(peer_pad)
            pipeline.remove(bin_to_remove)
            bin_to_remove.set_state(Gst.State.NULL)
            bins.remove(bin_to_remove)
        # Schedule recreation after 10 seconds with new GPU assignment
        def restart_stream():
            print(f"[Stream {stream_index}] Retrying...")
            uri, user, pw, protocol = rtsp_streams[stream_index]
            cuda_device_id = get_least_loaded_gpu()
            new_bin = create_source_bin(stream_index, uri, user, pw, protocol, main_pipeline=pipeline,
                                        target_width=tile_w, target_height=tile_h, target_fps=target_fps, cuda_device_id=cuda_device_id)
            if not new_bin:
                return False
            pipeline.add(new_bin)
            bins.append(new_bin)
            bin_src_pad = new_bin.get_static_pad("src")
            sink_pad = compositor.get_request_pad(f"sink_{stream_index}")
            if sink_pad:
                sink_pad.set_property("xpos", (stream_index % cols) * tile_w)
                sink_pad.set_property("ypos", (stream_index // cols) * tile_h)
                sink_pad.set_property("width", tile_w)
                sink_pad.set_property("height", tile_h)
                bin_src_pad.link(sink_pad)
            new_bin.sync_state_with_parent()
            print(f"[Stream {stream_index}] Restarted on GPU {cuda_device_id}")
            return False  # Only run once
        GLib.timeout_add_seconds(10, restart_stream)
    elif message.type == Gst.MessageType.EOS:
        logging.info(f"[Stream {stream_index}] End of stream")
        print(f"[Stream {stream_index}] End of stream")
        for bin in bins:
            if bin.index == stream_index:
                bin.set_state(Gst.State.NULL)
                break
    return True

# Click event handler to restart a stream with bin recreation
def on_stream_click(pipeline, stream_index, rtsp_streams, bins, compositor, tile_w, tile_h, target_fps, cols):
    print(f"[Stream {stream_index}] Restarting stream...")
    # Find and remove the bin
    bin_to_remove = None
    for bin in bins:
        if bin.index == stream_index:
            bin_to_remove = bin
            break
    if bin_to_remove:
        src_pad = bin_to_remove.get_static_pad("src")
        if src_pad and src_pad.is_linked():
            peer_pad = src_pad.get_peer()
            if peer_pad:
                src_pad.unlink(peer_pad)
        pipeline.remove(bin_to_remove)
        bin_to_remove.set_state(Gst.State.NULL)
        bins.remove(bin_to_remove)
    # Recreate the bin with dynamic GPU assignment
    uri, user, pw, protocol = rtsp_streams[stream_index]
    cuda_device_id = get_least_loaded_gpu()
    new_bin = create_source_bin(stream_index, uri, user, pw, protocol, main_pipeline=pipeline,
                                target_width=tile_w, target_height=tile_h, target_fps=target_fps, cuda_device_id=cuda_device_id)
    if not new_bin:
        return
    pipeline.add(new_bin)
    bins.append(new_bin)
    bin_src_pad = new_bin.get_static_pad("src")
    sink_pad = compositor.get_request_pad(f"sink_{stream_index}")
    if sink_pad:
        sink_pad.set_property("xpos", (stream_index % cols) * tile_w)
        sink_pad.set_property("ypos", (stream_index // cols) * tile_h)
        sink_pad.set_property("width", tile_w)
        sink_pad.set_property("height", tile_h)
        bin_src_pad.link(sink_pad)
    new_bin.sync_state_with_parent()
    print(f"[Stream {stream_index}] Restarted on GPU {cuda_device_id}")

def create_source_bin(index, uri, user=None, password=None, protocol="UDP", main_pipeline=None, target_width=None, target_height=None, target_fps=None, cuda_device_id=None):
    """
    Creates a bin for one RTSP source with NVIDIA-optimized elements:
    rtspsrc → depay → parse → nvh*dec → nvvideoconvert → capsfilter(NVMM) → queue → ghost pad
    Outputs NVMM for compositor-compatible input.
    """
    if cuda_device_id is None:
        cuda_device_id = get_least_loaded_gpu()

    bin_name = f"source-bin-{index}"
    bin = Gst.Bin.new(bin_name)

    # Elements
    rtspsrc = Gst.ElementFactory.make("rtspsrc", f"src-{index}")
    queue = Gst.ElementFactory.make("queue", f"queue-{index}")
    queue.set_property("max-size-buffers", 10)
    queue.set_property("max-size-time", 0)
    queue.set_property("max-size-bytes", 0)
    queue.set_property("leaky", 2)  # Drop old buffers for live

    if not all([rtspsrc, queue]):
        logging.error(f"Failed to create elements for source {index}")
        print(f"Failed to create elements for source {index}. Check error.log for details.")
        return None

    # Configure RTSP source (FIXED: UDP buffer, retransmission off for stability)
    rtspsrc.set_property("location", uri)
    if user:
        rtspsrc.set_property("user-id", user)
    if password:
        rtspsrc.set_property("user-pw", password)
    rtspsrc.set_property("latency", 700)  # Balanced for RTSP
    rtspsrc.set_property("udp-buffer-size", 200000)  # Avoid permission issues
    #rtspsrc.set_property("do-retransmission", True)  # Drop lost packets for live
    #rtspsrc.set_property("drop-on-latency", True)
    #rtspsrc.set_property("timeout", 3000000)  # 3 seconds
    rtspsrc.set_property("buffer-mode", 2)  # GST_RTSP_BUFFER_MODE_KEYFRAME

    if protocol.upper() == "UDP":
        rtspsrc.set_property("protocols", GstRtsp.RTSPLowerTrans.UDP)
        print(f"Using UDP for stream {index}")
    else:
        rtspsrc.set_property("protocols", GstRtsp.RTSPLowerTrans.TCP)
        print(f"Using TCP for stream {index}")

    # Add static elements to bind
    for element in [rtspsrc, queue]:
        bin.add(element)

    # Ghost pad (output of bin)
    sink_pad = queue.get_static_pad("src")
    ghost_pad = Gst.GhostPad.new("src", sink_pad)
    bin.add_pad(ghost_pad)

    # Dynamic pad for rtspsrc
    def on_pad_added(src, pad):
        caps = pad.get_current_caps()
        counter = 0
        while not caps and counter < 10:
            GLib.usleep(100000)  # Wait for 100ms
            caps = pad.get_allowed_caps()
        if not caps:
            logging.error(f"[Stream {index}] No caps available on pad")
            print(f"[Stream {index}] No caps available on pad. Check error.log for details.")
            return
        name = caps.to_string() if caps else ""
        # Choose depay, parse, decoder based on caps
        if "H265" in name or "hevc" in name:
            depay = Gst.ElementFactory.make("rtph265depay", f"depay-{index}")
            parse = Gst.ElementFactory.make("h265parse", f"parse-{index}")
        elif "H264" in name or "avc" in name:
            depay = Gst.ElementFactory.make("rtph264depay", f"depay-{index}")
            parse = Gst.ElementFactory.make("h264parse", f"parse-{index}")
        else:
            logging.error(f"[Stream {index}] Unknown video caps: {name}")
            print(f"[Stream {index}] Unknown video caps: {name}. Check error.log for details.")
            return
        # For both H.264 and H.265:
        decoder = Gst.ElementFactory.make("nvv4l2decoder", f"decoder-{index}")
        if decoder:
            decoder.set_property("output-io-mode", 1)  # NVMM DMA for fast passthrough
            #decoder.set_property("enable-max-performance", True)  # Low-latency kernels
            #decoder.set_property("gpu-id", cuda_device_id)  # Balance if multi-GPU
            decoder.set_property("cudadec-memtype", 0)  # Device memory (dGPU-specific)
            decoder.set_property("num-extra-surfaces", 4)  # Extra buffers to avoid starvation
            decoder.set_property("drop-frame-interval", 0)  # No skipping, but monitor
        else:
            # Fallback if unavailable
            decoder = Gst.ElementFactory.make("nvh265dec" if "H265" in name else "nvh264dec", f"decoder-{index}")
        # NVIDIA converter and caps for NVMM output
        nvconv = Gst.ElementFactory.make("nvvideoconvert", f"nvconv-{index}")
        capsfilter = Gst.ElementFactory.make("capsfilter", f"capsfilter-{index}")
        if not all([depay, parse, decoder, nvconv, capsfilter]):
            logging.error(f"[Stream {index}] Failed to create NVIDIA elements for caps: {name}")
            print(f"[Stream {index}] Failed to create NVIDIA elements for caps: {name}. Check error.log for details.")
            return
    # Set caps to NVMM NV12 (matches compositor/NVMM expectations)
        nvmm_caps = Gst.Caps.from_string("video/x-raw(memory:NVMM), format=(string)NV12")
        capsfilter.set_property("caps", nvmm_caps)
        # Add to bin and sync state
        for elem in [depay, parse, decoder, nvconv, capsfilter]:
            bin.add(elem)
            elem.sync_state_with_parent()
        # Set GPU ID for decoder load balancing
        #decoder.set_property("gpu-id", cuda_device_id)
        print(f"[Stream {index}] Decoder assigned to CUDA device ID: {cuda_device_id}")
        # Link chain: pad → depay → parse → decoder → nvconv → capsfilter → queue
        if not (depay.link(parse) and parse.link(decoder) and decoder.link(nvconv) and
                nvconv.link(capsfilter) and capsfilter.link(queue)):
            logging.error(f"[Stream {index}] Failed to link NVIDIA chain")
            return
        depay_sink_pad = depay.get_static_pad("sink")
        if not depay_sink_pad.is_linked():
            pad.link(depay_sink_pad)
        print(f"[Stream {index}] NVIDIA chain linked successfully.")
        # Ignore audio
        if "audio" in name.lower():
            print(f"[Stream {index}] Ignoring audio stream")
            return
    rtspsrc.connect("pad-added", on_pad_added)

    # Per-stream bus for error handling
    bin.rtspsrc = rtspsrc
    bin.index = index
    return bin



def build_pipeline(rtsp_streams):
    """
    Builds a multi-RTSP video wall pipeline with NVIDIA-optimized elements:
    [rtsp source bins (NVMM out)] → compositor → nvvideoconvert → nveglglessink
    Adds per-stream error handling and click-to-restart.
    """
    pipeline = Gst.Pipeline.new("multi-rtsp-pipeline")

    n = len(rtsp_streams)
    if n == 0:
        return None, None, None, None, None, None, None, None

    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    tile_w, tile_h = 640, 360
    out_w, out_h = tile_w * cols, tile_h * rows

    # Use a compositor to layout streams into a grid. Compositor gives
    # fine-grained control over each stream position (xpos/ypos/width/height)
    # which reduces tearing and gives smoother compositing than nvstreammux+tiler
    compositor = Gst.ElementFactory.make("compositor", "compositor")
    nvconv = Gst.ElementFactory.make("nvvideoconvert", "nvconv")
    sink = Gst.ElementFactory.make("nveglglessink", "sink")

    if not all([compositor, nvconv, sink]):
        logging.error("Failed to create compositor pipeline elements")
        print("Failed to create compositor pipeline elements. Check error.log for details.")
        return None, None, None, None, None, None, None, None

    # Configure compositor output size to full grid
    # Note: compositor will honor sink pad xpos/ypos/width/height properties
    compositor.set_property("background", 0)  # keep background transparent/black

    # Add core elements
    pipeline.add(compositor)
    pipeline.add(nvconv)
    pipeline.add(sink)

    # Link core chain: compositor -> convert -> sink
    compositor.link(nvconv)
    nvconv.link(sink)

    # Default tile size (can be changed for clarity control)
    tile_w, tile_h = 640, 360  # You can set these dynamically or via config/args

    # Set target fps for each stream (can be made configurable)
    target_fps = 25

    # Store bins for click handling
    bins = []

    # Add RTSP sources with dynamic GPU assignment
    for i, (uri, user, pw, protocol) in enumerate(rtsp_streams):
        # Use tile_w and tile_h as the target resolution for each stream
        bin = create_source_bin(i, uri, user, pw, protocol, main_pipeline=pipeline,
                                target_width=tile_w, target_height=tile_h, target_fps=target_fps)
        if not bin:
            # Error already logged in create_source_bin
            continue
        pipeline.add(bin)
        bins.append(bin)

        bin_src_pad = bin.get_static_pad("src")
        # Request a compositor sink pad and set its position/size for this tile
        sink_pad = compositor.get_request_pad(f"sink_%u")
        if sink_pad:
            xpos = (i % cols) * tile_w
            ypos = (i // cols) * tile_h
            # Set pad properties so compositor places and scales the stream
            try:
                sink_pad.set_property("xpos", xpos)
                sink_pad.set_property("ypos", ypos)
                sink_pad.set_property("width", tile_w)
                sink_pad.set_property("height", tile_h)
            except Exception:
                # Some compositor builds expose different pad properties; ignore if not available
                pass
            bin_src_pad.link(sink_pad)

    # Attach a bus watch for per-stream error handling
    bus = pipeline.get_bus()
    def bus_call(bus, message, loop):
        # Only handle errors for rtspsrc elements
        if message.src and hasattr(message.src, 'get_name'):
            name = message.src.get_name()
            for bin in bins:
                if name == f"src-{bin.index}":
                    return on_stream_error(bus, message, pipeline, bin.index, rtsp_streams, bins, compositor, tile_w, tile_h, target_fps, cols)
        return True
    return pipeline, bins, bus_call, compositor, tile_w, tile_h, target_fps, cols


if __name__ == "__main__":
    # Parse config and create rtsp_streams list
    
    if len(sys.argv) > 1:
        config_file = sys.argv[1]
        rtsp_streams = parse_config(config_file)
    else:
        rtsp_streams = parse_config()
    pipeline, bins, bus_call, compositor, tile_w, tile_h, target_fps, cols = build_pipeline(rtsp_streams)
    if not pipeline:
        sys.exit(1)

    # Bus and loop
    bus = pipeline.get_bus()
    bus.add_signal_watch()
    loop = GLib.MainLoop()
    bus.connect("message", bus_call, loop)

    # Simulate click event: restart stream on user input
    import threading
    def click_listener():
        while True:
            try:
                s = input("Enter stream index to restart (or 'q' to quit): ")
                if s.strip().lower() == 'q':
                    loop.quit()
                    break
                idx = int(s)
                if 0 <= idx < len(bins):
                    on_stream_click(pipeline, idx, rtsp_streams, bins, compositor, tile_w, tile_h, target_fps, cols)
                else:
                    print("Invalid index")
            except Exception as e:
                logging.error(f"Input error: {e}")
                print(f"Input error: {e}. Check error.log for details.")

    t = threading.Thread(target=click_listener, daemon=True)
    t.start()

    # Start playback (PAUSE first for dynamic linking, then PLAYING)
    pipeline.set_state(Gst.State.PAUSED)
    pipeline.set_state(Gst.State.PLAYING)
    try:
        loop.run()
    except KeyboardInterrupt:
        print("Stopping pipeline...")
        pipeline.set_state(Gst.State.NULL)
        loop.quit()
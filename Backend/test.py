from flask import Flask, request
import threading
import requests
import time

app = Flask(__name__)

ESP_IP = "http://172.25.110.200"   # ESP32 static IP
current_mode = "idle"

# ===== Flask API (for ESP communication) =====
@app.route('/fingerprint_data', methods=['POST'])
def receive_fingerprint():
    data = request.get_json()
    print(f"[DATA] Fingerprint received: {data}")
    return {"status": "ok"}

# ===== Background thread to control ESP =====
def esp_controller():
    global current_mode
    while True:
        print("\n=== ESP MODE CONTROLLER ===")
        print("1. Reading mode")
        print("2. Registering mode")
        print("3. Clearing mode")
        print("4. Idle (no action)")
        choice = input("Enter your choice: ")

        if choice == "1":
            current_mode = "reading"
        elif choice == "2":
            current_mode = "registering"
        elif choice == "3":
            current_mode = "clearing"
        elif choice == "4":
            current_mode = "idle"
        else:
            print("Invalid choice!")
            continue

        try:
            # Send mode to ESP
            r = requests.get(f"{ESP_IP}/set_mode", params={"mode": current_mode}, timeout=5)
            if r.status_code == 200:
                print(f"[OK] Mode '{current_mode}' set successfully on ESP.")
            else:
                print(f"[WARN] ESP responded with {r.status_code}")
        except Exception as e:
            print(f"[ERROR] Could not reach ESP32: {e}")

        time.sleep(2)  # small delay before next loop


# ===== Start Flask + Controller Thread =====
if __name__ == "__main__":
    threading.Thread(target=esp_controller, daemon=True).start()
    print("[SERVER] Flask server running at http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000)

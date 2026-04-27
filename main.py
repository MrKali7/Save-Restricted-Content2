import subprocess
import sys
import time
import os

def kill_port(port):
    """Forcefully closes any process using the specified port to avoid 'Connection in use' errors."""
    try:
        subprocess.run(["fuser", "-k", f"{port}/tcp"], check=False)
        print(f"✅ Port {port} cleared.")
    except Exception as e:
        print(f"⚠️ Could not clear port {port}: {e}")

def start_app():
    # Replit/Cloud Run typically use 8080. We use 0.0.0.0 for public access.
    port = os.environ.get("PORT", "8080")

    print(f"🚀 Preparing to start on port {port}...")
    kill_port(port)

    # Start Gunicorn (Web Server)
    # Binding to 0.0.0.0 is required for the app to be reachable externally.
    gunicorn_cmd = ["gunicorn", "app:app", "--bind", f"0.0.0.0:{port}", "--workers", "2"]
    gunicorn_proc = subprocess.Popen(gunicorn_cmd)

    # Start the Bot
    bot_proc = subprocess.Popen(["python3", "bot.py"])

    print("✅ Services are running.")

    try:
        while True:
            time.sleep(10)
            # Self-healing: restart processes if they crash
            if gunicorn_proc.poll() is not None:
                print("❌ Gunicorn died. Restarting...")
                kill_port(port)
                gunicorn_proc = subprocess.Popen(gunicorn_cmd)
            if bot_proc.poll() is not None:
                print("❌ Bot died. Restarting...")
                bot_proc = subprocess.Popen(["python3", "bot.py"])

    except KeyboardInterrupt:
        print("\n🛑 Shutting down...")
        gunicorn_proc.terminate()
        bot_proc.terminate()
        sys.exit(0)

if __name__ == "__main__":
    start_app()

from flask import Flask
import os
app = Flask(__name__)

@app.route("/")
def home():
    return "FIG BRANDS - App is running. Go to /seed-now"

@app.route("/seed-now")
def seed_now():
    return "SEEDED - seed-now is working. App is Live."

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

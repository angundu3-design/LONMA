from flask import Flask
import os
app = Flask(__name__)

MEMBERS = [
    {"name": "Marlon K. Angundu", "phone": "+254707780807", "project": "FIG", "role": "Chairman"},
    {"name": "Mary Ngotah", "phone": "+254719203286", "project": "GCB", "role": "Member"},
    {"name": "Celestine Ouko", "phone": "+254725543224", "project": "SC Johnsons", "role": "Member"},
]

@app.route("/")
def home():
    return (
        "<h1>F.I.G BRANDS</h1>"
        "<p>Welfare System</p>"
        "<p><a href='/members'>Members</a></p>"
        "<p><a href='/login'>Login / My Account</a></p>"
    )

@app.route("/members")
def members():
    rows = ""
    for m in MEMBERS:
        rows += (
            "<p><b>" + m["name"] + "</b><br>"
            "Phone: " + m["phone"] + "<br>"
            "Project: " + m["project"] + "<br>"
            "Role: " + m["role"] + "</p><hr>"
        )
    return "<h1>Members</h1>" + rows + "<p><a href='/'>Home</a></p>"

@app.route("/login")
def login():
    return (
        "<h1>Login</h1>"
        "<p>Your Name</p>"
        "<input id='myName' placeholder='Your full name'>"
        "<p>Your Email</p>"
        "<input id='myEmail' placeholder='Your email'>"
        "<p>Your Phone</p>"
        "<input id='myPhone' placeholder='Your phone'>"
        "<p><button onclick='saveMe()'>Save My Details</button></p>"
        "<p id='msg'></p>"
        "<p><a href='/account'>Go to My Account</a></p>"
        "<script>"
        "function saveMe(){"
        "localStorage.setItem('fig_name',document.getElementById('myName').value);"
        "localStorage.setItem('fig_email',document.getElementById('myEmail').value);"
        "localStorage.setItem('fig_phone',document.getElementById('myPhone').value);"
        "document.getElementById('msg').textContent='Saved - Go to My Account';"
        "}"
        "</script>"
    )

@app.route("/account")
def account():
    return (
        "<h1>My Account</h1>"
        "<p>Name: <b id='aName'>-</b></p>"
        "<p>Email: <b id='aEmail'>-</b></p>"
        "<p>Phone: <b id='aPhone'>-</b></p>"
        "<p>Contribution: KES 300 Monthly</p>"
        "<p><a href='/login'>Edit My Details</a></p>"
        "<p><a href='/'>Home</a></p>"
        "<script>"
        "document.getElementById('aName').textContent=localStorage.getItem('fig_name')||'Not set';"
        "document.getElementById('aEmail').textContent=localStorage.getItem('fig_email')||'Not set';"
        "document.getElementById('aPhone').textContent=localStorage.getItem('fig_phone')||'Not set';"
        "</script>"
    )

@app.route("/seed-now")
def seed_now():
    return "Members in list: " + str(len(MEMBERS))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

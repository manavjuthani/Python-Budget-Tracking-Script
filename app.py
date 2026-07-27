#!/usr/bin/env python3
from flask import Flask
import os
import report, sync, db
import webbrowser, threading, getpass, sys
from werkzeug.security import check_password_hash

# Initialize the core application object
app = Flask(__name__)
STORED_HASH = os.getenv("HASH")

# Map the root URL domain to the following Python function
@app.route("/")
def show_report():
    # For production use, this updates the DB on each run, currently thats not needed as its sandbox data
    # try:
    #     sync.run_sync()
    # except Exception as e:
    #     print("sync failed, showing cached data", e)
    return report.render_report()
    

def main():
    db.create_tables()
    if not check_password_hash(STORED_HASH,  getpass.getpass("Password: ")):
        print("Wrong password")
        sys.exit(1)

    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=False, use_reloader=False)   

if __name__ == "__main__":
    main()   
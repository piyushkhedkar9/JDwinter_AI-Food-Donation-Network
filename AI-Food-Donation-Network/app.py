from flask import Flask, render_template, jsonify

app = Flask(__name__)

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/api/health")
def health():
    return jsonify({
        "project": "AI Food Donation Network",
        "status": "Running Successfully",
        "version": "1.0"
    })

if __name__ == "__main__":
    app.run(debug=True)
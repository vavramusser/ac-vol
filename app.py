from flask import Flask, render_template, send_from_directory
import os
import requests

from api_scraper import api_scraper

api_scraper()

app = Flask(__name__)

@app.route('/')
def index():
    return send_from_directory('.', 'interface.html')

@app.route('/scraped_shifts.json')
def get_shifts():
    return send_from_directory('.', 'scraped_shifts.json')

if __name__ == '__main__':

    if not os.path.exists('scraped_shifts.json'):
        print("\n⚠️  WARNING: scraped_shifts.json not found!")
        print("Run scraper.py first to generate the data file.\n")
    
    print("\n🎬 American Cinematheque Volunteer Shifts")
    print("=" * 50)
    print("Server running at: http://127.0.0.1:5000")
    print("Press CTRL+C to quit")
    print("=" * 50 + "\n")
    
    app.run(debug=True, port=5000)

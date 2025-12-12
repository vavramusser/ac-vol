import requests
import re
import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import List, Dict, Optional
from urllib.parse import urlparse, parse_qs

def fetch_calandar_parameters(session):
    url = "https://americancinematheque.my.salesforce-sites.com/aero/gw_volunteers__jobcalendar"
    response = requests.get(url)
    print(f"calendar page loaded: {response.status_code}")
    return response.text

def extract_tokens(html):
    # find the Visualforce.remoting.Manager.add() block
    pattern = r'Visualforce\.remoting\.Manager\.add\((.*?)\)\);'
    match = re.search(pattern, html, re.DOTALL)
    if not match:
        print("coult not find remoting manager block")
        return None
    # extract JavaScript object
    js_content = match.group(1)
    # find visitor ID (vid)
    vid_match = re.search(r'"vid":\s*"([^"]+)"', js_content)
    # find getListShiftsWeb2 and tokens
    method_pattern = r'"name":\s*"getListShiftsWeb2".*?"ns":\s*"([^"]+)".*?"ver":\s*([\d.]+).*?"csrf":\s*"([^"]+)".*?"authorization":\s*"([^"]+)"'
    method_match = re.search(method_pattern, js_content, re.DOTALL)
    # store tokens
    tokens = {
        "vid": vid_match.group(1),
        "ns": method_match.group(1),
        "ver": int(float(method_match.group(2))),
        "csrf": method_match.group(3),
        "authorization": method_match.group(4)
    }
    return tokens

def fetch_shifts(session, tokens, start_date, end_date):
    url = "https://americancinematheque.my.salesforce-sites.com/aero/apexremote"
    # build request payload
    # based on Network response for original website
    payload = {
        "action": "GW_Volunteers.VOL_CTRL_JobCalendar",
        "method": "getListShiftsWeb2",
        "data": [
            "*",          # all campaigns (theaters)
            "*",          # all jobs (events)
            start_date,   # start date/time
            end_date,     # end date/time
            True,         # unknown flag
            False         # unknown flag
        ],
        "type": "rpc",
        "tid": 1,         # transaction ID
        "ctx": {
            "csrf": tokens["csrf"],
            "vid": tokens["vid"],
            "ns": tokens["ns"],
            "ver": tokens["ver"],
            "authorization": tokens["authorization"]
        }
    }
    # headers
    headers = {
        "Content-Type": "application/json",
        "Referer": "https://americancinematheque.my.salesforce-sites.com/aero/gw_volunteers__jobcalendar"
    }
    # fetch all shifts between start and end dates
    response = session.post(url, json = payload, headers = headers)
    print(f"Page loaded: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        return data
    else:
        print(f"error: {response.text}")
        return None
    
# map theater names
def format_theater_name_string(theater_code: str) -> str:

    theater_map = {
        "AT" : "Aero Theatre",
        "ET" : "Egyptian Theatre",
        "LF" : "Los Feliz 3 Theatre",
    }

    return theater_map.get(theater_code, theater_code)

# normalize shift types
def normalize_shift_type(text: str) -> str:

    if not text:
        return text
    
    # dictionary of mapping variations
    normalizations = {
        "Line Mtr" : "Line Monitor",
        "Lobby. Monitor" : "Lobby Monitor",
        "Photos" : "Photographer",
        "Wait List" : "Waitlist",
        "Wait Lst" : "Waitlist",
        "Waitlist" : "Waitlist",
    }
    
    if text in normalizations:
        return normalizations[text]
    
    return text

def format_time_string(time_string: str) -> str:

    # if the time string ends with "am" or "pm" (2 characters)
    if time_string.endswith("am") or time_string.endswith("pm"):
        am_pm = time_string[-2:]
        time = time_string[:-2]
    # if the time string ends with "a" or "p" (1 character)
    elif time_string.endswith("p"):
        am_pm = "pm"
        time = time_string[:-1]
    elif time_string.endswith("a"):
        am_pm = "am"
        time = time_string[:-1]
    else:
        # no am/pm indicator found
        return time_string

    # check if the time string has a colon
    if ":" in time_string:
        return f"{time} {am_pm}"
    else:
        return f"{time}:00 {am_pm}"
    
# format film runtime strings
def format_runtime_string(runtime_string: str) -> str:

    if runtime_string.endswith("m"):
        minutes = runtime_string[:-1]
        return f"{minutes} minutes"
    elif runtime_string.endswith("min"):
        minutes = runtime_string[:-3]
        return f"{minutes} minutes"
    else:
        return runtime_string
    
def parse_shift_infostring(shift_infostring):

    result = {

        "theater": None,
        "film_title": None,
        "film_start_time": None,
        "film_runtime": None,
        "shift_type": None
    }

    parts = shift_infostring.split()

    # theater
    result["theater"] = format_theater_name_string(parts[0])
    parts = parts[1:]

    # shift ID
    if parts: parts = parts[1:]

    # shift type
    # combine parts until reaches a digit
    shift_type_parts = []
    index = 0
    while index < len(parts) and not re.match(r'^\d', parts[index]):
        shift_type_parts.append(parts[index])
        index += 1
    if shift_type_parts:
        shift_type_final = normalize_shift_type(" ".join(shift_type_parts).title())
        parts = parts[index:]
        if shift_type_final:
            result["shift_type"] = shift_type_final

            # shift type tags
            if "Captain" in shift_type_final: result["shift_type_captain"] = True
            if "Usher" in shift_type_final: result["shift_type_usher"] = True
            if "Tickets" in shift_type_final or "Tix" in shift_type_final: result["shift_type_tickets"] = True
            if "Greeter" in shift_type_final: result["shift_type_greeter"] = True
            if "Line Monitor" in shift_type_final or "Line Mtr" in shift_type_final: result["job_type_linemonitor"] = True
            if "Outlide Line" in shift_type_final: result["job_type_outsideline"] = True
            if "Lobby Monitor" in shift_type_final or "Lobby. Monitor" in shift_type_final: result["shift_type_lobbymonitor"] = True
            if "Floater" in shift_type_final: result["shift_type_floater"] = True
            if "Seat Guard" in shift_type_final: result["shift_type_seatguard"] = True
            if "Photographer" in shift_type_final or "Photos" in shift_type_final: result["job_type_photographer"] = True

    # film time
    if parts:
        result["film_start_time"] = format_time_string(parts[0])
        parts = parts[1:]

    # film title
    # combine parts until reaches [number+m], [DCP], or [35mm]
    film_name_parts = []
    index = 0
    while index < len(parts):
        part = parts[index]
        # Check if this part matches end conditions
        if re.search(r'\d+m$', part) or part in ['DCP', '35mm']:
            break
        film_name_parts.append(part)
        index += 1
    if film_name_parts:
        result["film_title"] = " ".join(film_name_parts).title()
        parts = parts[index:]

    # production type (optional)
    if parts and "DCP" in parts:
        result["film_format"] = "DCP"
    elif parts and "35mm" in parts:
        result["film_format"] = "35mm"

    # film runtime
    for part in parts:
        if re.search(r'\d+m(?!m)(in)?$', part):
            result["film_runtime"] = format_runtime_string(part)

    # event add-ons (optional)
    if parts and "Intro" in parts:
        result["film_intro"] = True
    if parts and "Q&A" in parts:
        result["film_qa"] = True

    return result

def save_shifts_to_json(shifts: List[Dict], filename: str = "shifts.json"):
    with open(filename, 'w') as f:
        json.dump(shifts, f, indent=2, default=str)
    print(f"Saved {len(shifts)} shifts to {filename}")


def api_scraper():

    session = requests.Session()

    html = fetch_calandar_parameters(session)
    tokens = extract_tokens(html)

    start_date = "2025-12-1 0:0:0"
    end_date = "2026-02-28 0:0:0"

    data = fetch_shifts(session, tokens, start_date, end_date)
    shifts = data[0]['result']['v']
    print(f"Number of shifts: {len(shifts)}")

    all_shifts = []

    for shift in shifts:

        shift_info = {
            "shift_start_time": None,
            "shift_signup_url": None
        }

        shift_data = shift["v"]
        shift_infostring = shift_data["GW_Volunteers__Volunteer_Job__r"]["v"]["Name"]
        shift_info["shift_start_time"] = (datetime.fromtimestamp(shift_data["GW_Volunteers__Start_Date_Time__c"]/1000, tz = ZoneInfo("UTC")) + timedelta(hours = 8)).astimezone(ZoneInfo("America/Los_Angeles"))
        shift_duration = shift_data["GW_Volunteers__Duration__c"]
        if shift_duration != 0:
            shift_info["shift_duration"] = shift_duration
            shift_info["shift_end_time"] = (shift_info["shift_start_time"] + timedelta(hours = shift_duration)).astimezone(ZoneInfo("America/Los_Angeles"))
            shift_info["shift_volunteers_total"] = shift_data.get("GW_Volunteers__Total_Volunteers__c", None)
            shift_info["shift_volunteers_needed"] = shift_data["GW_Volunteers__Number_of_Volunteers_Still_Needed__c"]
            shift_info["shift_full"] = True if shift_info["shift_volunteers_needed"] == 0 else False
        shift_id = shift_data["Id"]
        job_id = shift_data["GW_Volunteers__Volunteer_Job__c"]
        shift_info["shift_signup_url"] = f"https://americancinematheque.my.salesforce-sites.com/aero/GW_Volunteers__VolunteersJobListingFS?Calendar=1&volunteerShiftId={shift_id}&jobId={job_id}"

        shift_info.update(parse_shift_infostring(shift_infostring))

        all_shifts.append(shift_info)

    if all_shifts:
        save_shifts_to_json(all_shifts, 'scraped_shifts.json')


if __name__ == "__main__":

    api_scraper()
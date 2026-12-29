import os, httpx, collections
c = httpx.Client(base_url="https://api.data.jambase.com/v3", headers={"Authorization": "Bearer " + os.environ["JAMBASE_API_KEY"]}, timeout=30)
ids = ["jambase:7673465"]
for v in c.get("/venues", params={"venueName": "Skyway", "geoStateIso": "US-MN"}).json().get("venues", []):
    print("SKY venue", v.get("identifier"), v.get("name"), v.get("x-numUpcomingEvents")); ids.append(v["identifier"])
d = c.get("/events", params={"venueId": "|".join(dict.fromkeys(ids)), "perPage": 100}).json()
print("SKY total", (d.get("pagination") or {}).get("totalItems"))
for e in d.get("events", []):
    print("SKY", e.get("startDate"), "|", (e.get("location") or {}).get("name"), "|", e.get("name"))

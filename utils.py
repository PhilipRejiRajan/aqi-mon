import math

import pandas as pd

NEAREST = "Nearest to campus"

CAMPUSES = {
    "Central": (12.9345, 77.6060),
    "Bannerghatta Road": (12.8780, 77.5950),
    "Kengeri": (12.8628, 77.4376),
    "Yeshwanthpur": (13.0370, 77.5370),
}

AQI_CATEGORIES = [
    {"limit": 50, "name": "Good", "emoji": "🟢", "colour": "#00b050", "text": "#ffffff", "box": "success", "advice": "Minimal health impact.", "outdoor": "Great conditions for any outdoor activity."},
    {"limit": 100, "name": "Satisfactory", "emoji": "🟢", "colour": "#92d050", "text": "#1a1a1a", "box": "success", "advice": "Minor breathing discomfort for sensitive people.", "outdoor": "Fine for most people. Sensitive people can take it easy."},
    {"limit": 200, "name": "Moderate", "emoji": "🟡", "colour": "#ffd500", "text": "#1a1a1a", "box": "warning", "advice": "Breathing discomfort for people with asthma, lung or heart disease.", "outdoor": "Sensitive people should keep outdoor exercise light."},
    {"limit": 300, "name": "Poor", "emoji": "🟠", "colour": "#ff9900", "text": "#1a1a1a", "box": "warning", "advice": "Breathing discomfort for most people on prolonged exposure.", "outdoor": "Shorten outdoor sessions and avoid heavy exercise."},
    {"limit": 400, "name": "Very Poor", "emoji": "🔴", "colour": "#ff0000", "text": "#ffffff", "box": "error", "advice": "Respiratory illness possible on prolonged exposure.", "outdoor": "Avoid outdoor exercise. Move activities indoors."},
    {"limit": 500, "name": "Severe", "emoji": "🟤", "colour": "#800000", "text": "#ffffff", "box": "error", "advice": "Affects healthy people and seriously affects those with illnesses.", "outdoor": "Stay indoors as much as possible."},
]

POLLUTANT_INFO = {
    "PM2.5": "Fine particles smaller than 2.5 micrometres. They reach deep into the lungs. Common sources: vehicles, burning and construction.",
    "PM10": "Coarse dust smaller than 10 micrometres. Common sources: road dust and construction.",
    "NO2": "Nitrogen dioxide, mostly from vehicle exhaust. It irritates the airways.",
    "SO2": "Sulphur dioxide, from burning coal and oil. It irritates the airways.",
    "CO": "Carbon monoxide, from incomplete burning of fuel such as in traffic.",
    "OZONE": "Ground-level ozone forms when sunlight reacts with vehicle and industrial fumes. It irritates the lungs.",
    "NH3": "Ammonia, from farming, waste and some industries.",
}

ACTIVITIES = {
    "Morning walk": (6, 9),
    "Sports practice": (15, 18),
    "Outdoor event": (9, 18),
}


def aqi_category(aqi):
    for category in AQI_CATEGORIES:
        if aqi <= category["limit"]:
            return category
    return AQI_CATEGORIES[-1]


def aqi_scale_table():
    rows = []
    low = 0
    for category in AQI_CATEGORIES:
        rows.append({"Range": f"{low} - {category['limit']}", "Category": f"{category['emoji']} {category['name']}", "Health impact": category["advice"]})
        low = category["limit"] + 1
    return pd.DataFrame(rows)


def clean_readings(readings):
    readings = readings.copy()
    for column in ["avg_value", "latitude", "longitude"]:
        readings[column] = pd.to_numeric(readings[column], errors="coerce")
    return readings


def distance_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def station_summary(readings, latitude, longitude):
    results = []

    for station, rows in readings.groupby("station"):
        first = rows.iloc[0]
        valid = rows.dropna(subset=["avg_value"])
        pollutants = set(valid["pollutant_id"])
        has_pm = "PM2.5" in pollutants or "PM10" in pollutants

        result = {
            "station": station,
            "latitude": first["latitude"],
            "longitude": first["longitude"],
            "distance_km": distance_km(latitude, longitude, first["latitude"], first["longitude"]),
            "aqi": None,
            "category": "Not enough data",
            "main_pollutant": "-",
            "colour": "#808080",
            "last_update": first["last_update"],
        }

        if len(pollutants) >= 3 and has_pm:
            worst = valid.loc[valid["avg_value"].idxmax()]
            category = aqi_category(worst["avg_value"])
            result["aqi"] = int(worst["avg_value"])
            result["category"] = category["name"]
            result["main_pollutant"] = worst["pollutant_id"]
            result["colour"] = category["colour"]

        results.append(result)

    table = pd.DataFrame(results)
    table["aqi"] = table["aqi"].astype("Int64")
    return table.sort_values("distance_km", ignore_index=True)


def usable_station_names(stations):
    return list(stations.dropna(subset=["aqi"])["station"])


def pick_station(stations, choice):
    usable = stations.dropna(subset=["aqi"])

    if usable.empty:
        return None

    if choice != NEAREST:
        matching = usable[usable["station"] == choice]
        if not matching.empty:
            return matching.iloc[0]

    return usable.iloc[0]


def campus_comparison(readings):
    rows = []

    for campus, (latitude, longitude) in CAMPUSES.items():
        nearest = pick_station(station_summary(readings, latitude, longitude), NEAREST)

        if nearest is None:
            continue

        rows.append(
            {
                "campus": campus,
                "station": nearest["station"],
                "distance_km": nearest["distance_km"],
                "aqi": int(nearest["aqi"]),
                "category": nearest["category"],
            }
        )

    return pd.DataFrame(rows)


def map_points(stations, latitude, longitude):
    points = stations.dropna(subset=["latitude", "longitude"])
    points = points[["latitude", "longitude", "colour"]].copy()
    points["size"] = 250
    campus = pd.DataFrame([{"latitude": latitude, "longitude": longitude, "colour": "#1f4fff", "size": 400}])
    return pd.concat([points, campus], ignore_index=True)


def hourly_to_table(data):
    table = pd.DataFrame(data["hourly"])
    table["time"] = pd.to_datetime(table["time"])
    table[["pm2_5", "pm10"]] = table[["pm2_5", "pm10"]].apply(pd.to_numeric, errors="coerce")
    return table


def download_day(table):
    return table["time"].max().normalize() - pd.Timedelta(days=2)


def past_hours(table, past_days):
    end = download_day(table)
    start = end - pd.Timedelta(days=past_days)
    return table[(table["time"] >= start) & (table["time"] < end)]


def smooth(history, hours):
    result = history.copy()
    result[["pm2_5", "pm10"]] = result[["pm2_5", "pm10"]].rolling(hours, min_periods=1).mean()
    return result


def daily_average(history):
    days = history["time"].dt.normalize()
    table = history.groupby(days)[["pm2_5", "pm10"]].mean().round(1)
    return table.rename_axis("date").reset_index()


def share_above(history, limit):
    valid = history["pm2_5"].dropna()
    return round((valid > limit).mean() * 100)


def forecast_dates(table):
    future = table[table["time"].dt.normalize() > download_day(table)]
    return list(future["time"].dt.date.unique())


def daily_pattern(history):
    hour = history["time"].dt.strftime("%H:00")
    pattern = history.groupby(hour)["pm2_5"].mean().round(1)
    return pattern.rename_axis("hour").reset_index()


def activity_hours(table, day, activity):
    start, end = ACTIVITIES[activity]
    same_day = table["time"].dt.date == day
    in_window = table["time"].dt.hour.between(start, end)
    hours = table[same_day & in_window].dropna(subset=["pm2_5"]).copy()
    hours["hour"] = hours["time"].dt.strftime("%H:00")
    return hours


def best_days(table, activity):
    rows = []

    for day in forecast_dates(table):
        hours = activity_hours(table, day, activity)

        if hours.empty:
            continue

        best = hours.loc[hours["pm2_5"].idxmin()]
        rows.append({"date": pd.Timestamp(day), "best_hour": best["hour"], "pm2_5": best["pm2_5"]})

    return pd.DataFrame(rows)

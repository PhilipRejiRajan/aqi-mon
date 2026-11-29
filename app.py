import streamlit as st

from data import load_cpcb_data, load_open_meteo_data
from utils import (
    ACTIVITIES,
    CAMPUSES,
    NEAREST,
    POLLUTANT_INFO,
    activity_hours,
    aqi_category,
    aqi_scale_table,
    best_days,
    campus_comparison,
    clean_readings,
    daily_average,
    daily_pattern,
    download_day,
    forecast_dates,
    hourly_to_table,
    map_points,
    past_hours,
    pick_station,
    share_above,
    smooth,
    station_summary,
    usable_station_names,
)

FILE_ERRORS = (KeyError, ValueError, TypeError)
MAP_LEGEND = "Blue: campus. Dark green: Good. Light green: Satisfactory. Yellow: Moderate. Orange: Poor. Red: Very Poor. Maroon: Severe. Grey: not enough data."
PM25_LIMIT = 60
PM_COLOURS = {"PM 2.5": "#2a78d6", "PM 10": "#eb6834"}
PAGE_STYLE = "<style>.stTabs [data-baseweb='tab']{font-size:1.05rem;padding:0.6rem 1rem;} h1{padding-bottom:0;}</style>"


def get_cpcb_readings():
    try:
        readings = clean_readings(load_cpcb_data())
    except FileNotFoundError:
        st.error("File not found: datasets/cpcb.json")
        return None
    except FILE_ERRORS as error:
        st.error(f"Could not read cpcb.json: {type(error).__name__}: {error}")
        return None

    if readings.empty:
        st.error("No Bengaluru rows found in cpcb.json")
        return None

    return readings


def get_hourly_data():
    try:
        hourly = hourly_to_table(load_open_meteo_data())
    except FileNotFoundError:
        st.error("File not found: datasets/open_meteo.json")
        return None
    except FILE_ERRORS as error:
        st.error(f"Could not read open_meteo.json: {type(error).__name__}: {error}")
        return None

    if hourly.empty:
        st.error("No hourly rows found in open_meteo.json")
        return None

    return hourly


def show_message(category, text):
    message_boxes = {"success": st.success, "warning": st.warning, "error": st.error}
    message_boxes[category["box"]](text)


def show_map(stations, latitude, longitude):
    points = map_points(stations, latitude, longitude)
    st.map(points, latitude="latitude", longitude="longitude", color="colour", size="size")
    st.caption(MAP_LEGEND)


def show_hero_card(aqi, category):
    html = f"<div style='background:{category['colour']};color:{category['text']};padding:24px;border-radius:16px;text-align:center'><div style='font-size:0.9rem'>Indian AQI</div><div style='font-size:4rem;font-weight:700;line-height:1.1'>{aqi}</div><div style='font-size:1.4rem'>{category['emoji']} {category['name']}</div></div>"
    st.markdown(html, unsafe_allow_html=True)


def show_overview(readings, stations, station_choice, latitude, longitude):
    nearest = pick_station(stations, station_choice)

    if nearest is None:
        st.warning("No station has enough data to calculate an AQI.")
        return

    aqi = int(nearest["aqi"])
    category = aqi_category(aqi)

    hero_column, info_column = st.columns([1, 2])

    with hero_column:
        show_hero_card(aqi, category)

    with info_column:
        col1, col2 = st.columns(2)
        col1.metric("Main pollutant", nearest["main_pollutant"], border=True)
        col2.metric("Station distance", f"{nearest['distance_km']:.1f} km", border=True)
        st.progress(min(aqi / 500, 1.0), text=f"{aqi} on the 0 to 500 Indian AQI scale")
        show_message(category, f"**{category['name']}:** {category['advice']}")
        st.info(f"**Outdoor activity:** {category['outdoor']}")

    if nearest["distance_km"] > 10:
        st.info("This station is more than 10 km away, so it may not reflect the air on campus.")

    map_column, chart_column = st.columns(2)

    with map_column:
        st.subheader("Nearby stations")
        show_map(stations, latitude, longitude)

    with chart_column:
        st.subheader("Pollutant sub-index")
        station_rows = readings[readings["station"] == nearest["station"]]
        st.bar_chart(station_rows.dropna(subset=["avg_value"]), x="pollutant_id", y="avg_value", color=category["colour"], x_label="Pollutant", y_label="Sub-index")

    st.caption(f"Station used: {nearest['station']}. Last update: {nearest['last_update']}.")

    pollutant = nearest["main_pollutant"]

    with st.expander(f"What is {pollutant}?"):
        st.write(POLLUTANT_INFO.get(pollutant, "No description available."))

    with st.expander("Indian AQI scale guide"):
        st.dataframe(aqi_scale_table(), hide_index=True)


def show_station_map(stations, latitude, longitude):
    st.subheader("Air quality monitoring stations")

    farthest = max(2, int(stations["distance_km"].max()) + 1)
    col1, col2 = st.columns(2)
    radius = col1.slider("Show stations within (km)", min_value=1, max_value=farthest, value=farthest)
    only_usable = col2.toggle("Only stations with an AQI")

    nearby = stations[stations["distance_km"] <= radius]

    if only_usable:
        nearby = nearby.dropna(subset=["aqi"])

    if nearby.empty:
        st.info("No stations match these filters.")
        return

    show_map(nearby, latitude, longitude)
    st.caption(f"Showing {len(nearby)} of {len(stations)} stations.")

    table = nearby[["station", "distance_km", "aqi", "category", "main_pollutant"]]
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "station": "Station",
            "distance_km": st.column_config.NumberColumn("Distance (km)", format="%.1f"),
            "aqi": "AQI",
            "category": "Category",
            "main_pollutant": "Main pollutant",
        },
    )
    st.download_button("Download stations CSV", table.to_csv(index=False), file_name="stations.csv", mime="text/csv")


def show_comparison(readings):
    st.subheader("Campus comparison")
    table = campus_comparison(readings)

    if table.empty:
        st.warning("No campus has a station with enough data.")
        return

    cleanest = table.loc[table["aqi"].idxmin()]
    worst = table.loc[table["aqi"].idxmax()]

    col1, col2 = st.columns(2)
    col1.metric("Cleanest air", cleanest["campus"], f"AQI {cleanest['aqi']}", delta_color="off", border=True)
    col2.metric("Most polluted", worst["campus"], f"AQI {worst['aqi']}", delta_color="off", border=True)

    st.bar_chart(table, x="campus", y="aqi", x_label="Campus", y_label="Indian AQI")

    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "campus": "Campus",
            "station": "Nearest usable station",
            "distance_km": st.column_config.NumberColumn("Distance (km)", format="%.1f"),
            "aqi": "AQI",
            "category": "Category",
        },
    )
    st.caption("Each campus uses its nearest station with enough data, so two campuses can share a station.")


def show_trends(hourly, past_days):
    history = past_hours(hourly, past_days)

    if history.dropna(subset=["pm2_5", "pm10"]).empty:
        st.warning("There is no past data in open_meteo.json for this period.")
        return

    valid = history.dropna(subset=["pm2_5"])
    peak = valid.loc[valid["pm2_5"].idxmax()]
    daily = daily_average(history)
    worst_day = daily.loc[daily["pm2_5"].idxmax()]

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Average PM2.5", f"{valid['pm2_5'].mean():.1f} µg/m³", border=True)
    col2.metric("Peak PM2.5", f"{peak['pm2_5']:.1f} µg/m³", border=True)
    col3.metric(f"Hours above {PM25_LIMIT} µg/m³", f"{share_above(history, PM25_LIMIT)}%", border=True)
    col4.metric("Worst day", worst_day["date"].strftime("%d %b"), border=True)

    st.subheader(f"PM2.5 and PM10 over the past {past_days} day(s)")
    option1, option2 = st.columns(2)
    chosen = option1.multiselect("Pollutants", list(PM_COLOURS), default=list(PM_COLOURS))
    smooth_on = option2.toggle("Smooth with a 6-hour average")

    if chosen:
        source = smooth(history, 6) if smooth_on else history
        chart_data = source.rename(columns={"pm2_5": "PM 2.5", "pm10": "PM 10"})
        st.line_chart(chart_data, x="time", y=chosen, color=[PM_COLOURS[name] for name in chosen], x_label="Time", y_label="µg/m³")
    else:
        st.info("Pick at least one pollutant to draw the chart.")

    daily_column, pattern_column = st.columns(2)

    with daily_column:
        st.subheader("Daily average PM2.5")
        st.bar_chart(daily, x="date", y="pm2_5", x_label="Date", y_label="µg/m³")

    with pattern_column:
        st.subheader("Average PM2.5 by hour")
        pattern = daily_pattern(history)
        st.bar_chart(pattern, x="hour", y="pm2_5", x_label="Hour of day", y_label="µg/m³")

    lowest = pattern.loc[pattern["pm2_5"].idxmin()]
    highest = pattern.loc[pattern["pm2_5"].idxmax()]
    st.info(f"On average, PM2.5 is lowest at {lowest['hour']} ({lowest['pm2_5']:.1f} µg/m³) and highest at {highest['hour']} ({highest['pm2_5']:.1f} µg/m³).")

    st.download_button("Download CSV", history.to_csv(index=False), file_name="pm_history.csv", mime="text/csv")


def show_advisor(hourly):
    st.subheader("Campus activity advisor")
    dates = forecast_dates(hourly)

    if not dates:
        st.warning("There is no forecast in open_meteo.json.")
        return

    col1, col2 = st.columns(2)
    activity = col1.selectbox("Activity", list(ACTIVITIES))
    day = col2.selectbox("Forecast date", dates, format_func=lambda date: date.strftime("%d %b %Y"))

    hours = activity_hours(hourly, day, activity)

    if hours.empty:
        st.warning("There is no forecast for these hours.")
        return

    best_index = hours["pm2_5"].idxmin()
    best = hours.loc[best_index]
    start, end = ACTIVITIES[activity]
    good_hours = int((hours["pm2_5"] <= PM25_LIMIT).sum())

    metric1, metric2, metric3 = st.columns(3)
    metric1.metric("Best hour", best["hour"], border=True)
    metric2.metric("Forecast PM2.5", f"{best['pm2_5']:.1f} µg/m³", border=True)
    metric3.metric(f"Hours under {PM25_LIMIT} µg/m³", f"{good_hours} of {len(hours)}", border=True)

    message = f"Best hour for **{activity.lower()}** is **{best['hour']}** (hours checked: {start:02d}:00 to {end:02d}:00)."

    if best["pm2_5"] > PM25_LIMIT:
        st.warning(f"{message} Even this is above {PM25_LIMIT} µg/m³, so consider moving indoors.")
    else:
        st.success(message)

    hours["Legend"] = "Other hours"
    hours.loc[best_index, "Legend"] = "Best hour"
    st.bar_chart(hours, x="hour", y="pm2_5", color="Legend", x_label="Hour", y_label="PM2.5 (µg/m³)")

    st.subheader(f"Best day for {activity.lower()}")
    days = best_days(hourly, activity)

    if not days.empty:
        top = days.loc[days["pm2_5"].idxmin()]
        st.info(f"Cleanest forecast day: **{top['date'].strftime('%d %b %Y')}** at {top['best_hour']} ({top['pm2_5']:.1f} µg/m³).")
        st.bar_chart(days, x="date", y="pm2_5", x_label="Date", y_label="Lowest PM2.5 (µg/m³)")

    st.caption("A suggestion based on a model forecast, not a safety guarantee.")


st.set_page_config(page_title="University AQI Monitor", page_icon="🌫️", layout="wide")
st.markdown(PAGE_STYLE, unsafe_allow_html=True)

st.sidebar.header("Settings")
campus = st.sidebar.selectbox("Campus", list(CAMPUSES))
latitude, longitude = CAMPUSES[campus]

readings = get_cpcb_readings()
hourly = get_hourly_data()
stations = None
station_choice = NEAREST

if readings is not None:
    stations = station_summary(readings, latitude, longitude)
    station_choice = st.sidebar.selectbox("Station (Overview tab)", [NEAREST] + usable_station_names(stations))

past_days = st.sidebar.slider("Past days (Trends tab)", min_value=1, max_value=30, value=7)
st.sidebar.button("Reload data files", on_click=st.cache_data.clear)

with st.sidebar.expander("About this app"):
    st.write("Station readings come from CPCB via data.gov.in. Hourly PM values are modelled by Open-Meteo and CAMS.")
    st.write("CPCB values are sub-indices. Open-Meteo values are concentrations in µg/m³. Do not compare them directly.")
    if hourly is not None:
        st.write(f"Open-Meteo snapshot date: {download_day(hourly).strftime('%d %b %Y')}")

st.title(" Christ University AQI Monitor")
st.caption(f"{campus} campus, Bengaluru")

overview_tab, map_tab, compare_tab, trends_tab, advisor_tab = st.tabs(["Overview", "Map", "Campuses", "Trends", "Activity advisor"])

with overview_tab:
    if stations is None:
        st.info("This tab needs the CPCB file.")
    else:
        show_overview(readings, stations, station_choice, latitude, longitude)

with map_tab:
    if stations is None:
        st.info("This tab needs the CPCB file.")
    else:
        show_station_map(stations, latitude, longitude)

with compare_tab:
    if readings is None:
        st.info("This tab needs the CPCB file.")
    else:
        show_comparison(readings)

with trends_tab:
    if hourly is None:
        st.info("This tab needs the Open-Meteo file.")
    else:
        show_trends(hourly, past_days)

with advisor_tab:
    if hourly is None:
        st.info("This tab needs the Open-Meteo file.")
    else:
        show_advisor(hourly)

st.divider()
st.caption("Saved snapshots. Station readings: CPCB via data.gov.in. Hourly PM data (modelled, Central campus area): Open-Meteo and CAMS.")

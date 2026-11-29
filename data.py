import json
from pathlib import Path

import pandas as pd
import streamlit as st

DATA_FOLDER = Path(__file__).parent / "datasets"


@st.cache_data
def read_json(filename):
    with open(DATA_FOLDER / filename, encoding="utf-8-sig") as file:
        return json.load(file)


def load_cpcb_data(city="Bengaluru"):
    table = pd.DataFrame(read_json("cpcb.json")["records"])
    return table[table["city"] == city]


def load_open_meteo_data():
    return read_json("open_meteo.json")

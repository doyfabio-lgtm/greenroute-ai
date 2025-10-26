# app.py - GreenRoute AI Streamlit prototype

### Author: Fabio Eiki Doy
### SNHU

import streamlit as st
import pandas as pd
import numpy as np
import folium
import osmnx as ox
import networkx as nx
from streamlit.components.v1 import html
import tempfile
import os

from greenroute_model import (
    get_graph_for_point,
    robust_get_route_edge_attributes,
    #compute_routes,
    compute_candidate_routes,
    #create_route_map,
    route_features,
    estimate_emissions,
    multi_objective_score
)

# ------------------- UI -------------------
st.set_page_config(page_title="GreenRoute AI", layout="wide")
st.title("🌍 GreenRoute AI — Eco-Efficient Route Finder")

with st.sidebar:
    st.header("Trip & Vehicle")
    center_lat = st.number_input("Map center latitude", value=28.5383)
    center_lon = st.number_input("Map center longitude", value=-81.3792)
    search_radius = st.slider("Map radius (meters)", 1000, 20000, 6000, step=500)
    start_addr = st.text_input("Start address or lat,lon", "28.5383,-81.3792")
    end_addr = st.text_input("Destination address or lat,lon", "28.4772,-81.4307")
    vehicle_type = st.selectbox("Vehicle type", ["gas","hybrid","electric"])
    alpha = st.slider("Eco weight (balance time vs emissions)", 0.0, 1.0, 0.05, 0.01)
    run = st.button("Find Routes")

# ------------------- Main -------------------
if run:
    status = st.empty()
    status.info("Loading road network (this may take ~30-60s)...")
    @st.cache_resource
    def load_graph(center_lat, center_lon, radius):
        return get_graph_for_point(center_lat, center_lon, dist_m=radius)
    G = load_graph(center_lat, center_lon, search_radius)
    status.info("Graph loaded. Finding nearest network nodes for addresses...")
    # parse start/end inputs
    def parse_latlon(txt):
        try:
            lat, lon = [float(x.strip()) for x in txt.split(",")]
            return lat, lon
        except Exception:
            # fallback to geocoding via OSMnx
            try:
                pt = ox.geocode(txt)
                return pt[0], pt[1]
            except Exception:
                st.error("Could not parse location: " + txt)
                return None
    s = parse_latlon(start_addr)
    e = parse_latlon(end_addr)
    if s is None or e is None:
        status.error("Invalid start or end.")
    else:
        s_lat, s_lon = s; e_lat, e_lon = e
        orig_node = ox.distance.nearest_nodes(G, s_lon, s_lat)
        dest_node = ox.distance.nearest_nodes(G, e_lon, e_lat)
        status.info("Computing candidate routes...")
        # Compute candidate routes
        with st.spinner("Computing eco-friendly routes..."):
             result = compute_candidate_routes(G, orig_node, dest_node)

             # Handle both values safely
             if result is None or result[0] is None or result[1] is None:
                  st.error("No valid route found between these points. Try choosing closer locations.")
                  st.stop()
             else:
                  df, paths = result
                  st.success("Route computation complete!")

        status.success(f"Found {len(paths)} candidate routes.")
        # Evaluate each route
        table = []
        for i, p in enumerate(paths):
            feats = route_features(G, p)
            emis = estimate_emissions(feats, vehicle_type)
            score = multi_objective_score(feats, alpha, vehicle_type)
            table.append({
                "route_id": i,
                "distance_km": round(feats['distance_km'],3),
                "time_min": round(feats['travel_time_min'],1),
                "intersections": feats['num_intersections'],
                "pct_highway": round(feats['pct_highway'],2),
                "emissions_g": round(emis,1),
                "score": round(score,4)
            })
        df = pd.DataFrame(table).sort_values(by=['score'])
        st.subheader("Route options (sorted by combined score)")
        st.dataframe(df.reset_index(drop=True))

        # pick best and fastest
        fastest_idx = df['time_min'].idxmin()
        eco_idx = df['emissions_g'].idxmin()
        fastest_row = df.loc[fastest_idx]
        eco_row = df.loc[eco_idx]

        # Map visualize
        status.info("Rendering map...")
        def route_latlon(G, route):
            return [(G.nodes[n]['y'], G.nodes[n]['x']) for n in route]

        center = ((s_lat+e_lat)/2,(s_lon+e_lon)/2)
        fmap = folium.Map(location=center, zoom_start=12, tiles="OpenStreetMap")
        # add candidate routes (light)
        colors = ['gray','orange','purple','cadetblue','magenta']
        for i,p in enumerate(paths):
            folium.PolyLine(route_latlon(G,p), color=colors[i%len(colors)], weight=3, opacity=0.5).add_to(fmap)
        # highlight chosen routes
        folium.PolyLine(route_latlon(G, paths[int(fastest_row['route_id'])]), color='blue', weight=5, opacity=0.9, tooltip='Fastest').add_to(fmap)
        folium.PolyLine(route_latlon(G, paths[int(eco_row['route_id'])]), color='green', weight=5, opacity=0.9, tooltip='Eco').add_to(fmap)
        folium.Marker((s_lat,s_lon), tooltip='Start').add_to(fmap)
        folium.Marker((e_lat,e_lon), tooltip='Destination').add_to(fmap)

        # save map to temp file and embed
        tmp = tempfile.NamedTemporaryFile(suffix='.html', delete=False)
        fmap.save(tmp.name)
        html(open(tmp.name, 'r', encoding='utf-8').read(), height=600)
        os.unlink(tmp.name)

        st.write("### Summary")

        # Display metrics for fastest and eco routes
        st.metric("Fastest: time (min)", f"{fastest_row['time_min']}", delta=None)
        st.metric("Eco: emissions (g CO₂)",f"{eco_row['emissions_g']}",delta=f"Saved {fastest_row['emissions_g'] - eco_row['emissions_g']:.1f} g")
        status.success("Done.")

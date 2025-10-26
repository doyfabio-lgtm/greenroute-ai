# 🌿 GreenRoute AI
An eco-routing AI web app built with Streamlit that finds environmentally friendly routes using OpenStreetMap data.

## 🚗 Overview
GreenRoute AI compares traditional “fastest” routes with optimized “eco” routes that minimize CO₂ emissions, balancing travel time and sustainability.

## 🧠 Features
- Dynamic route computation using OSMnx + NetworkX  
- Multi-objective AI scoring for time vs emissions  
- Interactive Streamlit web interface  
- Folium map visualization of eco vs fastest routes

## ⚙️ Run Locally
```bash
git clone https://github.com/<your-username>/greenroute-ai.git
cd greenroute-ai
pip install -r requirements.txt
streamlit run app.py

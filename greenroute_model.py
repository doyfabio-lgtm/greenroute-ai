# greenroute_model.py

### Author: Fabio Eiki Doy
### SNHU

import osmnx as ox
import networkx as nx
import pandas as pd
from itertools import islice

def get_graph_for_point(center_lat, center_lon, dist_m=3000):
    # small area graph (faster)
    G = ox.graph_from_point((center_lat, center_lon), dist=dist_m, network_type="drive")
    try:
        G = ox.add_edge_speeds(G)
        G = ox.add_edge_travel_times(G)
    except Exception:
        pass
    return G

def robust_get_route_edge_attributes(G, route, attributes):
    edge_attrs = []
    for u, v in zip(route[:-1], route[1:]):
        try:
            edge_dict = G[u][v]
        except KeyError:
            continue
        chosen_key = None
        if len(edge_dict) == 1:
            chosen_key = next(iter(edge_dict.keys()))
        else:
            min_len = None
            for k, attr in edge_dict.items():
                if 'length' in attr:
                    if min_len is None or attr['length'] < min_len:
                        min_len = attr['length']; chosen_key = k
            if chosen_key is None:
                chosen_key = next(iter(edge_dict.keys()))
        attrs = {}
        for a in attributes:
            attrs[a] = edge_dict[chosen_key].get(a, None)
        edge_attrs.append(attrs)
    return edge_attrs

def route_features(G, route):
    edges = robust_get_route_edge_attributes(G, route, ['length','highway','speed_kph','travel_time'])
    lengths = [(e.get('length') or 0.0) for e in edges]
    distance_km = sum(lengths)/1000.0
    travel_times_min = []
    for e in edges:
        if e.get('travel_time') is not None:
            travel_times_min.append(e['travel_time']/60.0)
        else:
            spd = e.get('speed_kph') or 40.0
            travel_times_min.append(((e.get('length') or 0)/1000.0)/spd*60.0)
    travel_time_min = sum(travel_times_min)
    degs = [G.degree(n) for n in route]
    num_intersections = sum(1 for d in degs if d>2)
    total_len = sum(lengths) + 1e-9
    highway_len = 0.0
    for e in edges:
        hw = e.get('highway')
        if hw:
            hw_tag = hw[0] if isinstance(hw,list) else hw
            if hw_tag in ['motorway','trunk','primary']:
                highway_len += (e.get('length') or 0.0)
    pct_highway = highway_len/total_len
    return dict(distance_km=distance_km, travel_time_min=travel_time_min, num_intersections=num_intersections, pct_highway=pct_highway)

# basic emission constants (prototype)
BASE_GPKM = {'gas':240, 'hybrid':150, 'electric':0}
STOP_PENALTY_G = 10
ELEV_PENALTY_G = 5
SPEED_PENALTY_FACTOR = 20

def estimate_emissions(features, vehicle_type='gas'):
    gpkm = BASE_GPKM.get(vehicle_type, 240)
    e = features['distance_km'] * gpkm
    e += STOP_PENALTY_G * features['num_intersections']
    e += ELEV_PENALTY_G * features.get('elevation_gain_m',0)/100.0
    e += SPEED_PENALTY_FACTOR * (1 - features['pct_highway']) * features['distance_km']
    return e

def multi_objective_score(features, alpha=0.05, vehicle_type='gas'):
    t = features['travel_time_min'] / 60.0
    e = estimate_emissions(features, vehicle_type) / 1000.0
    return (1-alpha)*t + alpha*e

def compute_candidate_routes(G, orig_node, dest_node, k=5):
    """Compute k candidate routes safely, skipping invalid or disconnected ones."""
    try:
        G_simple = nx.DiGraph(G)
        paths = list(islice(nx.shortest_simple_paths(G_simple, orig_node, dest_node, weight='travel_time'), 0, k))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        print("⚠️ No valid route found between origin and destination.")
        return None, None

    valid_paths = [p for p in paths if p is not None and len(p) > 1]
    if not valid_paths:
        print("⚠️ No valid paths were generated.")
        return None, None

    results = []
    for i, p in enumerate(valid_paths):
        feats = route_features(G, p)
        score = multi_objective_score(feats, alpha=0.05)
        emissions = estimate_emissions(feats)
        results.append({**feats, 'score': score, 'emissions_g': emissions, 'route_id': i})

    df = pd.DataFrame(results)
    return df, valid_paths
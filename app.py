"""Analyse des derniers matchs NBA par rapport à un seuil.

Installation : pip install streamlit requests pandas altair
Lancement    : streamlit run app.py
"""
import altair as alt
import pandas as pd
import requests
import streamlit as st

STATS = {
    "Points": ["PTS"],
    "Rebonds": ["REB"],
    "Passes": ["AST"],
    "3 points réussis": ["FG3M"],
    "Points + rebonds + passes": ["PTS", "REB", "AST"],
}

st.set_page_config(page_title="Seuil NBA", page_icon="🏀")
st.title("Seuil NBA")


SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
WEB = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba"


def lire(url, **params):
    r = requests.get(url, params=params, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=86400, show_spinner="Chargement des joueurs…")
def liste_joueurs():
    joueurs = {}
    for t in lire(f"{SITE}/teams")["sports"][0]["leagues"][0]["teams"]:
        for p in lire(f"{SITE}/teams/{t['team']['id']}/roster")["athletes"]:
            joueurs[p["fullName"]] = p["id"]
    return joueurs


@st.cache_data(ttl=3600, show_spinner="Récupération des matchs…")
def matchs(player_id, saison):
    # ESPN désigne la saison par son année de fin : 2026-27 donne 2027
    log = lire(f"{WEB}/athletes/{player_id}/gamelog", season=int(saison[:4]) + 1)
    lignes = {}
    for type_saison in log.get("seasonTypes", []):
        if "Preseason" in type_saison.get("displayName", ""):
            continue
        for categorie in type_saison.get("categories", []):
            for m in categorie.get("events", []):
                info = log["events"][m["eventId"]]
                v = dict(zip(log["labels"], m["stats"]))
                lieu = "@" if info.get("atVs") == "@" else "vs"
                lignes[m["eventId"]] = {
                    "GAME_DATE": info["gameDate"],
                    "ADVERSAIRE": f"{lieu} {info['opponent']['abbreviation']}",
                    "WL": info.get("gameResult", ""),
                    "MIN": v["MIN"],
                    "PTS": int(v["PTS"]),
                    "REB": int(v["REB"]),
                    "AST": int(v["AST"]),
                    "FG3M": int(v["3PT"].split("-")[0]),
                }
    df = pd.DataFrame(list(lignes.values()))
    if not df.empty:
        df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"], utc=True).dt.tz_convert("America/New_York")
        df = df.sort_values("GAME_DATE", ascending=False)
    return df


try:
    joueurs = liste_joueurs()
except Exception as e:
    st.error(f"ESPN n'a pas répondu. Recharge la page. Détail : {e}")
    st.stop()
nom = st.selectbox("Joueur", sorted(joueurs), index=None, placeholder="Tape un nom")
col1, col2 = st.columns(2)
stat = col1.selectbox("Statistique", list(STATS))
seuil = col2.number_input("Seuil", min_value=0.5, value=20.5, step=1.0)
nb = col1.slider("Nombre de matchs", 5, 30, 10)
saison = col2.selectbox("Saison", ["2026-27", "2025-26"])

if not nom:
    st.info("Choisis un joueur pour lancer l'analyse.")
    st.stop()

try:
    df = matchs(joueurs[nom], saison)
except Exception as e:
    st.error(f"ESPN n'a pas répondu. Réessaie dans un instant. Détail : {e}")
    st.stop()

if df.empty:
    st.warning("Aucun match pour ce joueur sur cette saison.")
    st.stop()

# Les matchs sont triés du plus récent au plus ancien
df = df.head(nb).copy()
df["Valeur"] = df[STATS[stat]].sum(axis=1)
df["Date"] = df["GAME_DATE"]
df["Résultat"] = df["Valeur"].gt(seuil).map({True: "Au-dessus", False: "Pas au-dessus"})
df = df.sort_values("Date")
df["Match"] = df["Date"].dt.strftime("%d/%m") + " " + df["ADVERSAIRE"]

reussis = int((df["Valeur"] > seuil).sum())
a, b, c = st.columns(3)
a.metric(f"Au-dessus de {seuil:g}", f"{reussis}/{len(df)}", f"{reussis / len(df):.0%}", delta_color="off")
b.metric("Moyenne", f"{df['Valeur'].mean():.1f}")
c.metric("Médiane", f"{df['Valeur'].median():g}")

barres = alt.Chart(df).mark_bar().encode(
    x=alt.X("Match:N", sort=None, title=None),
    y=alt.Y("Valeur:Q", title=stat),
    color=alt.Color(
        "Résultat:N",
        scale=alt.Scale(domain=["Au-dessus", "Pas au-dessus"], range=["#1a9850", "#d73027"]),
        legend=alt.Legend(orient="top", title=None),
    ),
    tooltip=["Match", "Valeur", "MIN", "WL"],
)
ligne = alt.Chart(pd.DataFrame({"s": [seuil]})).mark_rule(strokeDash=[6, 4]).encode(y="s:Q")
st.altair_chart(barres + ligne, use_container_width=True)

st.dataframe(
    df.iloc[::-1][["Match", "Valeur", "MIN", "PTS", "REB", "AST", "FG3M", "WL"]],
    hide_index=True,
)
st.caption("Un petit échantillon récent ne garantit rien pour le prochain match.")

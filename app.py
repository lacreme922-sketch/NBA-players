"""Analyse des derniers matchs NBA par rapport à un seuil.

Installation : pip install streamlit nba_api pandas altair
Lancement    : streamlit run app.py
"""
import altair as alt
import pandas as pd
import streamlit as st
from nba_api.stats.endpoints import playergamelog
from nba_api.stats.static import players

STATS = {
    "Points": ["PTS"],
    "Rebonds": ["REB"],
    "Passes": ["AST"],
    "3 points réussis": ["FG3M"],
    "Points + rebonds + passes": ["PTS", "REB", "AST"],
}

st.set_page_config(page_title="Seuil NBA", page_icon="🏀")
st.title("Seuil NBA")


@st.cache_data
def liste_joueurs():
    return {p["full_name"]: p["id"] for p in players.get_active_players()}


@st.cache_data(ttl=3600, show_spinner="Récupération des matchs…")
def matchs(player_id, saison):
    log = playergamelog.PlayerGameLog(player_id=player_id, season=saison, timeout=30)
    return log.get_data_frames()[0]


joueurs = liste_joueurs()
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
    st.error(f"La NBA n'a pas répondu. Réessaie dans un instant. Détail : {e}")
    st.stop()

if df.empty:
    st.warning("Aucun match pour ce joueur sur cette saison.")
    st.stop()

# L'API renvoie les matchs du plus récent au plus ancien
df = df.head(nb).copy()
df["Valeur"] = df[STATS[stat]].sum(axis=1)
df["Date"] = pd.to_datetime(df["GAME_DATE"], format="mixed")
df["Résultat"] = df["Valeur"].gt(seuil).map({True: "Au-dessus", False: "Pas au-dessus"})
df = df.sort_values("Date")
df["Match"] = df["Date"].dt.strftime("%d/%m") + " " + df["MATCHUP"].str[4:]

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

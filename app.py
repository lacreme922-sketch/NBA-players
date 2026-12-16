"""Analyse des derniers matchs NBA par rapport à un seuil.

Installation : pip install streamlit requests pandas
Lancement    : streamlit run app.py
"""
from html import escape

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
st.markdown("""<style>
.carte{background:linear-gradient(160deg,#14213d,#0b0f1a);border:2px solid #ff8a3d;border-radius:24px;padding:18px;color:#fff;margin-bottom:12px}
.haut{display:flex;justify-content:space-between;align-items:flex-end;gap:8px}
.nom{font-size:28px;font-weight:800;line-height:1.1}
.info{color:#aab4cf;font-size:14px}
.photo{width:52%;max-width:220px}
.gros{font-size:56px;font-weight:900;line-height:1}
.taux{text-align:right;font-size:44px;font-weight:900;line-height:1}
.jauge{height:10px;background:#2a3350;border-radius:5px;margin:10px 0 16px}
.jauge div{height:10px;background:#ff8a3d;border-radius:5px}
.defil{overflow-x:auto}
.barres{display:flex;align-items:flex-end;gap:5px;height:210px;position:relative}
.col{flex:1;min-width:24px;text-align:center;font-size:12px}
.barre{border-radius:8px 8px 2px 2px}
.adv{font-size:9px;color:#aab4cf;height:26px;margin-top:4px}
.ligne{position:absolute;left:0;right:0;border-top:2px dashed #fff;opacity:.7}
</style>""", unsafe_allow_html=True)
st.title("🏀 Seuil NBA")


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
        equipe = t["team"]
        for p in lire(f"{SITE}/teams/{equipe['id']}/roster")["athletes"]:
            joueurs[p["fullName"]] = {
                "id": p["id"],
                "equipe": equipe.get("abbreviation", ""),
                "poste": p.get("position", {}).get("abbreviation", ""),
                "photo": p.get("headshot", {}).get("href", ""),
            }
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
nom = st.selectbox("Joueur", sorted(joueurs), index=None, placeholder="🔎 Tape un nom")
stat = st.pills("Statistique", list(STATS), default="Points") or "Points"
nb = st.pills("Derniers matchs", [5, 10, 20], default=10) or 10
lieu = st.pills("Lieu", ["Tous", "Domicile", "Extérieur"], default="Tous") or "Tous"
saison = st.pills("Saison", ["2026-27", "2025-26"], default="2026-27") or "2026-27"

if not nom:
    st.info("Choisis un joueur pour lancer l'analyse.")
    st.stop()

joueur = joueurs[nom]
try:
    df = matchs(joueur["id"], saison)
except Exception as e:
    st.error(f"ESPN n'a pas répondu. Réessaie dans un instant. Détail : {e}")
    st.stop()

if not df.empty and lieu != "Tous":
    df = df[df["ADVERSAIRE"].str.startswith("@") == (lieu == "Extérieur")]
if df.empty:
    st.warning("Aucun match trouvé avec ces choix.")
    st.stop()

tout = df[STATS[stat]].sum(axis=1)  # du plus récent au plus ancien
defaut = max(0.5, int(tout.head(nb).median()) + 0.5)
seuil = st.number_input("Seuil (utilise − et +)", min_value=0.5, value=defaut, step=1.0,
                        key=f"{nom}-{stat}")

valeurs = tout.head(nb)
reussis = int((valeurs > seuil).sum())
taux = reussis / len(valeurs)
haut = max(valeurs.max(), seuil, 1)

colonnes = ""
for v, adv in reversed(list(zip(valeurs, df["ADVERSAIRE"].head(nb)))):
    couleur = "#1fae5b" if v > seuil else "#e8e8e8" if v == seuil else "#d63c3c"
    colonnes += (f'<div class="col"><b>{v}</b>'
                 f'<div class="barre" style="height:{int(v / haut * 150)}px;background:{couleur}"></div>'
                 f'<div class="adv">{escape(adv)}</div></div>')

photo = f'<img class="photo" src="{escape(joueur["photo"])}">' if joueur["photo"] else ""
st.markdown(
    f'<div class="carte"><div class="haut"><div><div class="nom">{escape(nom)}</div>'
    f'<div class="info">{escape(joueur["equipe"])} · {escape(joueur["poste"])}</div>'
    f'<div class="gros">{seuil:g}</div><div class="info">{stat}</div></div>{photo}</div>'
    f'<div class="taux">{taux:.0%}</div>'
    f'<div class="info" style="text-align:right">{reussis} sur {len(valeurs)} au-dessus</div>'
    f'<div class="jauge"><div style="width:{taux:.0%}"></div></div>'
    f'<div class="defil"><div class="barres">{colonnes}'
    f'<div class="ligne" style="bottom:{int(seuil / haut * 150) + 30}px"></div></div></div></div>',
    unsafe_allow_html=True,
)

a, b, c = st.columns(3)
a.metric("Moyenne", f"{valeurs.mean():.1f}")
b.metric("Médiane", f"{valeurs.median():g}")
c.metric("Minutes", f"{pd.to_numeric(df['MIN'].head(nb), errors='coerce').mean():.0f}")

with st.expander("Détail des matchs"):
    detail = df.head(nb).assign(Date=df["GAME_DATE"].head(nb).dt.strftime("%d/%m"))
    st.dataframe(detail[["Date", "ADVERSAIRE", "MIN", "PTS", "REB", "AST", "FG3M", "WL"]], hide_index=True)

st.caption("Un petit échantillon récent ne garantit rien pour le prochain match.")

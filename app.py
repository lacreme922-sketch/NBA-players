"""Analyse des derniers matchs NBA par rapport à un seuil.

Installation : pip install streamlit requests pandas
Lancement    : streamlit run app.py
"""
from concurrent.futures import ThreadPoolExecutor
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
                "equipe_id": equipe["id"],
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
                    "ID": m["eventId"],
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
def historique(nom_joueur):
    try:
        return nom_joueur, matchs(joueurs[nom_joueur]["id"], "2026-27")
    except Exception:
        return nom_joueur, None


def scoreboard(jour):
    return lire(f"{SITE}/scoreboard", dates=jour.strftime("%Y%m%d")).get("events", [])


def clubs(e):
    return [c["team"]["abbreviation"] for c in e["competitions"][0]["competitors"]]


@st.cache_data(ttl=600)
def soiree():
    """Matchs pas encore terminés (date US) et équipes qui ont joué la veille."""
    jour = pd.Timestamp.now(tz="America/New_York")
    for _ in range(4):
        events = [e for e in scoreboard(jour) if e["status"]["type"]["state"] != "post"]
        if events:
            break
        jour += pd.Timedelta(days=1)
    veille = {c for e in scoreboard(jour - pd.Timedelta(days=1)) for c in clubs(e)}
    return {e["shortName"]: clubs(e) for e in events}, veille


page = st.pills("Rubrique", ["Joueur", "Top", "Sélections"], default="Joueur") or "Joueur"
if page == "Sélections":
    st.subheader("Sélections du soir")
    pct = st.slider("Taux de réussite minimum (%)", 50, 100, 80, 10)
    nb = st.pills("Derniers matchs", [5, 10], default=10) or 10
    if st.button("Générer les sélections", type="primary"):
        try:
            affiches, veille_soir = soiree()
        except Exception as e:
            st.error(f"ESPN n'a pas répondu : {e}")
            st.stop()
        if not affiches:
            st.warning("Aucun match ce soir.")
        minimums = {"Points": 10, "Rebonds": 5, "Passes": 4, "3 points réussis": 2}
        k = -(-pct * nb // 100)  # nombre de matchs à réussir, arrondi au-dessus
        limite = pd.Timestamp.now(tz="America/New_York") - pd.Timedelta(days=10)
        for affiche, equipes_soir in affiches.items():
            noms = [n for n, j in joueurs.items() if j["equipe"] in equipes_soir]
            with st.spinner(f"Analyse de {affiche}…"), ThreadPoolExecutor(max_workers=8) as pool:
                logs = list(pool.map(historique, noms))
            with st.expander(f"🏀 {affiche}", expanded=True):
                for eq in equipes_soir:
                    if eq in veille_soir:
                        st.warning(f"{eq} est en back-to-back (a joué la veille)")
                for stat_nom, plancher in minimums.items():
                    choix = []
                    for n, d in logs:
                        if d is None or len(d) < nb or d["GAME_DATE"].iloc[0] < limite:
                            continue
                        v = d[STATS[stat_nom]].sum(axis=1).head(nb)
                        ligne = int(v.sort_values(ascending=False).iloc[k - 1])
                        if ligne >= plancher:
                            choix.append((ligne, int((v >= ligne).sum()), n, joueurs[n]["equipe"]))
                    st.markdown(f"**{stat_nom}**")
                    if not choix:
                        st.write("Aucune sélection.")
                    for ligne, ok, n, eq in sorted(choix, reverse=True)[:5]:
                        st.write(f"{n} ({eq}) : {ligne}+ ({ok}/{nb})")
                rates = sum(d is None for _, d in logs)
                if rates:
                    st.caption(f"{rates} joueurs non chargés.")
        st.caption("Vérifie les blessures avant le match. Ces taux passés ne sont pas des chances de gagner.")
    st.stop()

if page == "Top":
    st.subheader("Les plus réguliers des matchs du soir")
    stat = st.pills("Statistique", ["Points", "Rebonds", "Passes", "3 points réussis"], default="Points") or "Points"
    reglages = {"Points": 10, "Rebonds": 5, "Passes": 4, "3 points réussis": 2}
    mini = st.number_input("Au moins", min_value=1, value=reglages[stat], key=f"top-{stat}")
    nb = st.pills("Derniers matchs", [5, 10, 20], default=10) or 10
    taux_min = st.slider("Taux de réussite minimum (%)", 50, 100, 90, 5)
    if st.button("Lancer la recherche", type="primary"):
        try:
            soir = {c for equipes_soir in soiree()[0].values() for c in equipes_soir}
        except Exception as e:
            st.error(f"ESPN n'a pas répondu : {e}")
            st.stop()
        noms = [n for n, j in joueurs.items() if j["equipe"] in soir]
        if not noms:
            st.warning("Aucun match trouvé ce soir.")
            st.stop()
        resultats, rates = [], 0
        barre = st.progress(0.0, text="Analyse des joueurs…")
        with ThreadPoolExecutor(max_workers=8) as pool:
            for i, (n, d) in enumerate(pool.map(historique, noms), 1):
                barre.progress(i / len(noms), text=f"{i} / {len(noms)} joueurs")
                if d is None:
                    rates += 1
                    continue
                if len(d) < nb:
                    continue
                v = d[STATS[stat]].sum(axis=1).head(nb)
                reussis = int((v >= mini).sum())
                if reussis * 100 >= taux_min * nb:
                    resultats.append({"Joueur": n, "Équipe": joueurs[n]["equipe"],
                                      "Taux %": round(100 * reussis / nb),
                                      "Moyenne": round(float(v.mean()), 1), "Pire match": int(v.min())})
        barre.empty()
        if rates:
            st.warning(f"{rates} joueurs n'ont pas pu être chargés.")
        if resultats:
            st.dataframe(pd.DataFrame(resultats).sort_values(["Taux %", "Moyenne"], ascending=False),
                         hide_index=True)
        else:
            st.info("Personne n'atteint ce taux. Baisse le seuil ou le pourcentage.")
        st.caption("Sur des centaines de joueurs, certains atteignent 90 % par hasard.")
    st.stop()

nom = st.selectbox("Joueur", sorted(joueurs), index=None, placeholder="🔎 Tape un nom")
stat = st.pills("Statistique", list(STATS), default="Points") or "Points"
nb = st.pills("Derniers matchs", [5, 10, 20], default=10) or 10
lieu = st.pills("Lieu", ["Tous", "Domicile", "Extérieur"], default="Tous") or "Tous"
saison = st.pills("Saison", ["2026-27", "2025-26"], default="2026-27") or "2026-27"

if not nom:
    st.info("Choisis un joueur pour lancer l'analyse.")
    st.stop()

mini = st.slider("Minutes jouées au minimum", 0, 40, 0)
joueur = joueurs[nom]
try:
    df = matchs(joueur["id"], saison)
except Exception as e:
    st.error(f"ESPN n'a pas répondu. Réessaie dans un instant. Détail : {e}")
    st.stop()

if not df.empty and lieu != "Tous":
    df = df[df["ADVERSAIRE"].str.startswith("@") == (lieu == "Extérieur")]
if not df.empty:
    df = df[pd.to_numeric(df["MIN"], errors="coerce") >= mini]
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

def bilan(masque_ou_serie):
    v = masque_ou_serie
    if len(v) == 0:
        return "aucun match"
    return f"{(v > seuil).mean():.0%} ({int((v > seuil).sum())}/{len(v)}), moyenne {v.mean():.1f}"


@st.cache_data(ttl=3600)
def encaisses(equipe_id, saison):
    data = lire(f"{SITE}/teams/{equipe_id}/schedule", season=int(saison[:4]) + 1)
    pts = []
    for e in data.get("events", []):
        for c in e["competitions"][0]["competitors"]:
            if str(c["id"]) != str(equipe_id) and "score" in c:
                pts.append(float(c["score"]["value"]))
    return sum(pts) / len(pts) if pts else None


st.subheader("Analyse")
t1, t2, t3, t4 = st.tabs(["Forme", "Adversaire", "Contexte", "Cote"])

with t1:
    for libelle, n in [("5 derniers", 5), ("10 derniers", 10), ("20 derniers", 20), ("Saison", len(tout))]:
        st.write(f"**{libelle}** : {bilan(tout.head(n))}")
    minutes = pd.to_numeric(df["MIN"], errors="coerce")
    st.write(f"**Minutes** : {minutes.head(5).mean():.1f} sur les 5 derniers, {minutes.mean():.1f} sur la saison")
    ecart = valeurs - seuil
    st.write(f"**Marge moyenne** : {ecart.mean():+.1f} par rapport au seuil")
    st.write(f"**Matchs serrés** (à 2 près) : {int((ecart.abs() <= 2).sum())} sur {len(valeurs)}")
    if len(valeurs) > 1:
        st.write(f"**Régularité** : écart-type de {valeurs.std():.1f} (plus il est bas, plus il est régulier)")

with t2:
    equipes = {j["equipe"]: j["equipe_id"] for j in joueurs.values() if j["equipe"] != joueur["equipe"]}
    try:
        affiches_soir, veille_soir = soiree()
    except Exception:
        affiches_soir, veille_soir = {}, set()
    prevu = next((e for paire in affiches_soir.values() if joueur["equipe"] in paire
                  for e in paire if e != joueur["equipe"]), None)
    if joueur["equipe"] in veille_soir and prevu:
        st.warning(f"{joueur['equipe']} est en back-to-back pour son prochain match")
    options = sorted(equipes)
    adv = st.selectbox("Adversaire", options, index=options.index(prevu) if prevu in options else None,
                       placeholder="Choisis l'équipe", key=f"adv-{nom}")
    if adv:
        try:
            deux = [matchs(joueur["id"], a) for a in ("2026-27", "2025-26")]
            histo = pd.concat([d for d in deux if not d.empty])
            face = histo[histo["ADVERSAIRE"].str.split().str[-1] == adv]
            st.write(f"**Face à {adv}** (2 saisons) : "
                     f"{bilan(face[STATS[stat]].sum(axis=1)) if len(face) else 'aucun match'}")
            if len(face):
                st.dataframe(face.sort_values("GAME_DATE", ascending=False).assign(
                    Date=lambda d: d["GAME_DATE"].dt.strftime("%d/%m/%y"))[
                    ["Date", "ADVERSAIRE", "MIN", "PTS", "REB", "AST", "FG3M", "WL"]], hide_index=True)
            moyenne = encaisses(equipes[adv], saison)
            if moyenne:
                st.write(f"**{adv} encaisse** {moyenne:.1f} points par match ({saison})")
        except Exception as e:
            st.error(f"Données adversaire indisponibles : {e}")

with t3:
    try:
        cal = lire(f"{SITE}/teams/{joueur['equipe_id']}/schedule", season=int(saison[:4]) + 1)
        jours = {pd.Timestamp(e["date"]).tz_convert("America/New_York").date() for e in cal["events"]}
        veille = df["GAME_DATE"].apply(lambda d: (d - pd.Timedelta(days=1)).date() in jours)
        temps = pd.to_numeric(df["MIN"], errors="coerce")
        for libelle, masque in [("En back-to-back", veille), ("Avec du repos", ~veille)]:
            detail_min = f", {temps[masque].mean():.0f} min" if masque.any() else ""
            st.write(f"**{libelle}** : {bilan(tout[masque])}{detail_min}")
    except Exception:
        st.write("Calendrier indisponible pour le back-to-back.")
    coequipiers = sorted(n for n, j in joueurs.items() if j["equipe"] == joueur["equipe"] and n != nom)
    star = st.selectbox("Effet de l'absence d'un coéquipier", coequipiers, index=None)
    if star:
        try:
            autre = matchs(joueurs[star]["id"], saison)
            avec = df["ID"].isin(autre["ID"] if not autre.empty else [])
            st.write(f"**Avec {star}** : {bilan(tout[avec])}")
            st.write(f"**Sans {star}** : {bilan(tout[~avec])}")
        except Exception as e:
            st.error(f"Données indisponibles : {e}")

with t4:
    cote = st.number_input("Cote proposée (plus de " + f"{seuil:g})", min_value=1.01, value=1.80, step=0.05)
    requis = 1 / cote
    st.write(f"**Taux nécessaire pour ne pas perdre** : {requis:.0%}")
    st.write(f"**Taux observé** sur {len(valeurs)} matchs : {taux:.0%} ({(taux - requis) * 100:+.0f} points)")
    st.warning("Un écart positif sur peu de matchs ne prouve pas que le pari est rentable.")

with st.expander("Détail des matchs"):
    detail = df.head(nb).assign(Date=df["GAME_DATE"].head(nb).dt.strftime("%d/%m"))
    st.dataframe(detail[["Date", "ADVERSAIRE", "MIN", "PTS", "REB", "AST", "FG3M", "WL"]], hide_index=True)

st.caption("Un petit échantillon récent ne garantit rien pour le prochain match.")

"""Analyse des derniers matchs NBA par rapport à un seuil.

Installation : pip install streamlit requests pandas
Lancement    : streamlit run app.py
"""
from concurrent.futures import ThreadPoolExecutor
from html import escape
import re
from math import erf, floor, sqrt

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

st.set_page_config(page_title="NOVA · NBA", page_icon="🏀")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@600;900&family=Rajdhani:wght@500;700&display=swap');
.stApp{background:radial-gradient(ellipse at 50% -10%,#3b1a78 0,#0a0b24 45%,#02030a);color:#eef4ff}
.stApp::before{content:"";position:fixed;inset:45% -50% 0;pointer-events:none;opacity:.22;
 background:linear-gradient(#00f0ff 1px,transparent 1px) 0 0/44px 44px,linear-gradient(90deg,#00f0ff 1px,transparent 1px) 0 0/44px 44px;
 transform:perspective(320px) rotateX(58deg);animation:sol 3s linear infinite}
@keyframes sol{to{background-position:0 44px,0 0}}
@keyframes reflet{to{background-position:200% 0}}
@keyframes halo{50%{box-shadow:0 0 38px #b14bffaa,inset 0 0 30px #00f0ff22}}
header[data-testid="stHeader"]{background:transparent}
.stApp p,.stApp label,.stApp summary{color:#eef4ff;font-family:Rajdhani,sans-serif;font-size:17px;font-weight:700}
.stApp h3{font-family:Orbitron,sans-serif;font-size:19px;color:#7ff6ff}
.logo{font:900 62px Orbitron,sans-serif;text-align:center;letter-spacing:14px;background:linear-gradient(90deg,#00f0ff,#b14bff,#ff3df0,#00f0ff);background-size:200%;-webkit-background-clip:text;color:transparent;animation:reflet 5s linear infinite;filter:drop-shadow(0 0 18px #7a5cff)}
.sous{text-align:center;font:600 11px Orbitron,sans-serif;letter-spacing:6px;color:#7ff6ff;margin-bottom:18px}
.carte{background:linear-gradient(150deg,#ffffff18,#ffffff05);border:1px solid #00f0ff88;border-radius:26px;padding:20px;color:#fff;margin-bottom:12px;backdrop-filter:blur(14px);animation:halo 3s ease-in-out infinite;box-shadow:0 0 18px #00f0ff44;font-family:Rajdhani,sans-serif}
.haut{display:flex;justify-content:space-between;align-items:flex-end;gap:8px}
.nom{font:900 24px Orbitron,sans-serif;line-height:1.2}
.info{color:#9fd4ff;font-size:15px;font-weight:700}
.photo{width:52%;max-width:230px;filter:drop-shadow(0 0 16px #00f0ffaa)}
.gros{font:900 56px Orbitron,sans-serif;color:#fff;text-shadow:0 0 22px #00f0ff}
.taux{text-align:right;font:900 42px Orbitron,sans-serif;color:#7ff6ff;text-shadow:0 0 18px #00f0ff}
.jauge{height:10px;background:#1a2350;border-radius:5px;margin:10px 0 16px}
.jauge div{height:10px;border-radius:5px;background:linear-gradient(90deg,#00f0ff,#b14bff,#ff3df0);box-shadow:0 0 14px #b14bff}
.defil{overflow-x:auto}
.barres{display:flex;align-items:flex-end;gap:5px;height:210px;position:relative}
.col{flex:1;min-width:24px;text-align:center;font-size:13px}
.barre{border-radius:8px 8px 2px 2px;box-shadow:0 0 12px #ffffff33}
.adv{font-size:9px;color:#9fd4ff;height:26px;margin-top:4px}
.ligne{position:absolute;left:0;right:0;border-top:2px dashed #7ff6ff;box-shadow:0 0 8px #00f0ff}
.pick{display:flex;justify-content:space-between;align-items:center;gap:10px;background:linear-gradient(90deg,#00f0ff1f,#b14bff1f);border:1px solid #b14bff66;border-radius:16px;padding:8px 14px;margin-bottom:8px;color:#fff;font:700 17px Rajdhani,sans-serif}
.pick img{width:52px;height:40px;object-fit:cover}
.pick span{flex:1}
.pick b{font:900 20px Orbitron,sans-serif;color:#7ff6ff;text-shadow:0 0 10px #00f0ff}
[data-testid="stMetric"],[data-testid="stExpander"]{background:#ffffff0d;border:1px solid #00f0ff44;border-radius:16px;padding:8px}
[data-testid="stMetricValue"]{font-family:Orbitron,sans-serif;color:#7ff6ff}
.stButton button{width:100%;background:linear-gradient(90deg,#00c2ff,#8a2be2,#ff3df0);border:0;border-radius:14px;box-shadow:0 0 22px #8a2be2aa}
.stButton button p{font-family:Orbitron,sans-serif;font-size:14px}
</style><div class="logo">NOVA</div><div class="sous">NBA · ANALYSE NOUVELLE GÉNÉRATION</div>""", unsafe_allow_html=True)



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


@st.cache_data(ttl=3600)
def bilan_equipe(equipe_id):
    """Victoires et écart moyen de points, sur la saison et les 10 derniers matchs."""
    ecarts, marques = [], []
    for e in sorted(lire(f"{SITE}/teams/{equipe_id}/schedule").get("events", []), key=lambda e: e["date"]):
        c = e["competitions"][0]
        if not c["status"]["type"]["completed"]:
            continue
        moi = next(x for x in c["competitors"] if str(x["id"]) == str(equipe_id))
        autre = next(x for x in c["competitors"] if x is not moi)
        ecarts.append(float(moi["score"]["value"]) - float(autre["score"]["value"]))
        marques.append((float(moi["score"]["value"]), float(autre["score"]["value"])))
    dix = ecarts[-10:]
    return {"pour": sum(x[0] for x in marques) / len(marques), "contre": sum(x[1] for x in marques) / len(marques),
            "n": len(ecarts), "v": sum(x > 0 for x in ecarts), "diff": sum(ecarts) / len(ecarts),
            "v10": sum(x > 0 for x in dix), "n10": len(dix), "diff10": sum(dix) / len(dix)}


@st.cache_data(ttl=600)
def cotes_soir():
    jour = pd.Timestamp.now(tz="America/New_York")
    for _ in range(4):
        evs = [e for e in scoreboard(jour) if e["status"]["type"]["state"] != "post"]
        if evs:
            break
        jour += pd.Timedelta(days=1)
    sortie = {}
    for e in evs:
        o = (e["competitions"][0].get("odds") or [{}])[0]
        sortie[e["shortName"]] = (o.get("details"), o.get("overUnder"))
    return sortie


def phi(x):
    return 0.5 * (1 + erf(x / sqrt(2)))


def montante(affiche, details, total, veille):
    """Le pari à cote d'environ 2 (handicap ou total, ~1,91) que le modèle juge le plus probable."""
    ext, dom = affiche.replace(" VS ", " @ ").split(" @ ")
    ids = {j["equipe"]: j["equipe_id"] for j in joueurs.values()}
    b = {eq: bilan_equipe(ids[eq]) for eq in (dom, ext)}
    force = {eq: 0.6 * x["diff"] + 0.4 * x["diff10"] for eq, x in b.items()}
    marge = force[dom] - force[ext] + 2.5 - 2 * (dom in veille) + 2 * (ext in veille)
    options = []
    m = re.match(r"([A-Z]{2,4}) ([+-]?\d+(?:\.\d+)?)", details or "")
    if m:
        fav, h = m.group(1), -abs(float(m.group(2)))
        autre = ext if fav == dom else dom
        mf = marge if fav == dom else -marge
        p = phi((mf + h) / 12)
        options.append((p, f"{fav} {h:g} (handicap)", f"Écart attendu {mf:+.1f} pts pour {fav}, ligne à {h:g}"))
        options.append((1 - p, f"{autre} +{abs(h):g} (handicap)", f"{autre} ne perd pas de plus de {abs(h):g} pts dans {100 * (1 - p):.0f} % des cas du modèle"))
    if total:
        tot = (b[dom]["pour"] + b[ext]["contre"]) / 2 + (b[ext]["pour"] + b[dom]["contre"]) / 2
        p = phi((tot - total) / 17)
        options.append((p, f"Plus de {total:g} points", f"Total attendu {tot:.1f} pts, ligne à {total:g}"))
        options.append((1 - p, f"Moins de {total:g} points", f"Total attendu {tot:.1f} pts, ligne à {total:g}"))
    return max(options) if options else None


def pronostic(affiche, veille):
    ext, dom = affiche.replace(" VS ", " @ ").split(" @ ")
    ids = {j["equipe"]: j["equipe_id"] for j in joueurs.values()}
    b = {eq: bilan_equipe(ids[eq]) for eq in (dom, ext)}
    force = {eq: 0.6 * x["diff"] + 0.4 * x["diff10"] for eq, x in b.items()}
    # écart attendu pour l'équipe à domicile : niveau, avantage du terrain, fatigue
    marge = force[dom] - force[ext] + 2.5 - 2 * (dom in veille) + 2 * (ext in veille)
    p = 0.5 * (1 + erf(marge / (13 * sqrt(2))))
    gagnant, perdant, p = (dom, ext, p) if p >= 0.5 else (ext, dom, 1 - p)
    g, q = b[gagnant], b[perdant]
    raisons = [f"Saison : {g['v']}/{g['n']} victoires contre {q['v']}/{q['n']} pour {perdant}",
               f"Forme : {g['v10']}/{g['n10']} sur les derniers matchs contre {q['v10']}/{q['n10']}",
               f"Écart moyen : {g['diff']:+.1f} points contre {q['diff']:+.1f}"]
    if gagnant == dom:
        raisons.append("Joue à domicile")
    if perdant in veille:
        raisons.append(f"{perdant} a joué la veille")
    return gagnant, round(100 * p), raisons


@st.cache_data(ttl=600)
def blessures():
    """{nom du joueur: statut ESPN}"""
    return {i["athlete"]["displayName"]: i.get("status", "?")
            for equipe in lire(f"{SITE}/injuries")["injuries"] for i in equipe["injuries"]}


def absent(statut):
    return statut.lower() in ("out", "suspension", "injured reserve", "doubtful")


try:
    blesses = blessures()
except Exception:
    blesses = {}
    st.warning("Liste des blessés indisponible : vérifie toi-même les absents.")

page = st.pills("Rubrique", ["Joueur", "Top", "Sélections", "Montante", "Montante joueur", "Combiné joueurs"], default="Joueur") or "Joueur"
if page == "Combiné joueurs":
    st.subheader("Combiné joueurs du soir")
    st.caption("Plusieurs sélections sûres par match, à combiner pour atteindre une cote d'au moins 2,00.")
    legs = st.pills("Sélections par match", [2, 3, 4], default=2) or 2
    if st.button("Générer le combiné", type="primary"):
        try:
            affiches, veille_soir = soiree()
        except Exception as e:
            st.error(f"ESPN n'a pas répondu : {e}")
            st.stop()
        planchers = {"Points": 10, "Rebonds": 5, "Passes": 4, "3 points réussis": 2}
        limite = pd.Timestamp.now(tz="America/New_York") - pd.Timedelta(days=10)
        for affiche, equipes_soir in affiches.items():
            noms = [x for x, j in joueurs.items() if j["equipe"] in equipes_soir and not absent(blesses.get(x, ""))]
            with st.spinner(f"Analyse de {affiche}…"), ThreadPoolExecutor(max_workers=8) as pool:
                logs = list(pool.map(historique, noms))
            choix = []
            for x, d in logs:
                if d is None or len(d) < 10 or d["GAME_DATE"].iloc[0] < limite:
                    continue
                for stat_nom, plancher in planchers.items():
                    v = d[STATS[stat_nom]].sum(axis=1).head(10)
                    ligne = int(v.sort_values(ascending=False).iloc[7])
                    if ligne >= plancher:
                        choix.append(((v >= ligne).mean(), ligne / max(v.mean(), 1), x, stat_nom, ligne - 0.5))
            vus, pris = set(), []
            for c in sorted(choix, reverse=True):
                if c[2] not in vus and len(pris) < legs:
                    vus.add(c[2])
                    pris.append(c)
            proba = 1.0
            lignes = ""
            for taux, _, x, stat_nom, ligne in pris:
                proba *= taux
                lignes += f'<div class="info">▸ {escape(x)} : plus de {ligne:g} {escape(stat_nom.lower())} ({taux:.0%} des 10 derniers)</div>'
            if pris:
                st.markdown(f'<div class="carte"><div class="haut"><div class="nom">{escape(affiche)}</div>'
                            f'<div class="taux">{proba:.0%}</div></div><div class="jauge"><div style="width:{proba:.0%}"></div></div>{lignes}</div>',
                            unsafe_allow_html=True)
            else:
                st.caption(f"{affiche} : aucun pick.")
        st.warning("Vérifie que la cote combinée chez ton bookmaker est bien d'au moins 2,00 : sinon ajoute une sélection. "
                   "Combiner ne rend pas le pari plus sûr : les chances s'additionnent en se multipliant, donc elles baissent à chaque ajout.")
    st.stop()

if page == "Montante joueur":
    st.subheader("Montante joueur du soir")
    st.caption("Un pick par match sur une ligne placée au niveau ou au-dessus de la moyenne du joueur : "
               "le genre de ligne payé autour de 2,00 ou plus. Vérifie que ta cote est bien d'au moins 2,00.")
    if st.button("Générer la montante joueur", type="primary"):
        try:
            affiches, veille_soir = soiree()
        except Exception as e:
            st.error(f"ESPN n'a pas répondu : {e}")
            st.stop()
        planchers = {"Points": 10, "Rebonds": 5, "Passes": 4, "3 points réussis": 2}
        limite = pd.Timestamp.now(tz="America/New_York") - pd.Timedelta(days=10)
        total, n = 1.0, 0
        for affiche, equipes_soir in affiches.items():
            noms = [x for x, j in joueurs.items() if j["equipe"] in equipes_soir and not absent(blesses.get(x, ""))]
            with st.spinner(f"Analyse de {affiche}…"), ThreadPoolExecutor(max_workers=8) as pool:
                logs = list(pool.map(historique, noms))
            meilleur = None
            for x, d in logs:
                if d is None or len(d) < 10 or d["GAME_DATE"].iloc[0] < limite:
                    continue
                for stat_nom, plancher in planchers.items():
                    v = d[STATS[stat_nom]].sum(axis=1)
                    moy = v.mean()
                    if moy < plancher:
                        continue
                    ligne = floor(moy) + 0.5 if floor(moy) + 0.5 >= moy else floor(moy) + 1.5
                    recent, saison_taux = (v.head(10) > ligne).mean(), (v > ligne).mean()
                    score = 0.6 * recent + 0.4 * saison_taux
                    if meilleur is None or score > meilleur[0]:
                        meilleur = (score, x, stat_nom, ligne, recent, saison_taux, moy)
            if not meilleur:
                st.caption(f"{affiche} : aucun pick.")
                continue
            score, x, stat_nom, ligne, recent, saison_taux, moy = meilleur
            total *= score
            n += 1
            st.markdown(f'<div class="carte"><div class="info">{escape(affiche)}</div><div class="haut"><div class="nom">{escape(x)}<br>'
                        f'<small>Plus de {ligne:g} · {stat_nom}</small></div><div class="taux">{score:.0%}</div></div>'
                        f'<div class="jauge"><div style="width:{score:.0%}"></div></div>'
                        f'<div class="info">▸ Moyenne {moy:.1f} · au-dessus {recent:.0%} des 10 derniers, {saison_taux:.0%} de la saison</div>'
                        f'</div>', unsafe_allow_html=True)
        if n:
            st.write(f"**Combiné des {n} picks** : chances estimées {total:.1%} (si les matchs sont indépendants).")
        st.warning("Les lignes sont estimées : les vraies lignes et cotes viennent de ton bookmaker. Un seul pick perdu fait perdre le combiné.")
    st.stop()

if page == "Montante":
    st.subheader("Montante du soir")
    st.caption("Un pari par match, à cote d'environ 2 (handicap ou total, autour de 1,91). Vérifie la cote chez ton bookmaker.")
    if st.button("Générer la montante", type="primary"):
        try:
            affiches, veille_soir = soiree()
            cotes = cotes_soir()
        except Exception as e:
            st.error(f"ESPN n'a pas répondu : {e}")
            st.stop()
        total_p, n = 1.0, 0
        for affiche in affiches:
            try:
                res = montante(affiche, *cotes.get(affiche, (None, None)), veille_soir)
            except Exception:
                res = None
            if not res:
                st.caption(f"{affiche} : pas de ligne de cote disponible.")
                continue
            p, pari, raison = res
            total_p *= p
            n += 1
            st.markdown(f'<div class="carte"><div class="info">{escape(affiche)}</div><div class="haut"><div class="nom">{escape(pari)}</div>'
                        f'<div class="taux">{p:.0%}</div></div><div class="jauge"><div style="width:{p:.0%}"></div></div>'
                        f'<div class="info">▸ {escape(raison)}</div></div>', unsafe_allow_html=True)
        if n:
            st.write(f"**Combiné des {n} paris** : cote d'environ {1.91 ** n:.1f}, chances estimées {total_p:.1%}.")
        st.warning("Les pourcentages sont une estimation simple, ignorent les blessés, et un combiné se perd dès qu'un pari tombe. Ne mise que ce que tu peux perdre.")
    st.stop()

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
                try:
                    gagnant, proba, raisons = pronostic(affiche, veille_soir)
                    st.markdown(f'<div class="carte"><div class="info">VAINQUEUR PROBABLE</div>'
                                f'<div class="haut"><div class="nom">{gagnant}</div><div class="taux">{proba}%</div></div>'
                                f'<div class="jauge"><div style="width:{proba}%"></div></div>'
                                + "".join(f'<div class="info">▸ {escape(r)}</div>' for r in raisons)
                                + '</div>', unsafe_allow_html=True)
                except Exception:
                    st.caption("Pronostic indisponible pour ce match.")
                for n, statut in blesses.items():
                    if n in joueurs and joueurs[n]["equipe"] in equipes_soir:
                        icone = "❌" if absent(statut) else "⚠️"
                        st.write(f"{icone} {n} ({joueurs[n]['equipe']}) : {statut}")
                for stat_nom, plancher in minimums.items():
                    choix = []
                    for n, d in logs:
                        if absent(blesses.get(n, "")) or d is None or len(d) < nb or d["GAME_DATE"].iloc[0] < limite:
                            continue
                        v = d[STATS[stat_nom]].sum(axis=1).head(nb)
                        ligne = int(v.sort_values(ascending=False).iloc[k - 1])
                        if ligne >= plancher:
                            choix.append((ligne, int((v >= ligne).sum()), n, joueurs[n]["equipe"]))
                    st.markdown(f"**{stat_nom}**")
                    if not choix:
                        st.write("Aucune sélection.")
                    for ligne, ok, n, eq in sorted(choix, reverse=True)[:5]:
                        st.markdown(f'<div class="pick"><img src="{escape(joueurs[n]["photo"])}">'
                                    f'<span>{escape(n)}{" ⚠️ incertain" if n in blesses else ""}<br><small>{eq} · {ok}/{nb}</small></span><b>{ligne}+</b></div>',
                                    unsafe_allow_html=True)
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
        noms = [n for n, j in joueurs.items() if j["equipe"] in soir and not absent(blesses.get(n, ""))]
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
if nom in blesses:
    st.warning(f"Blessure : {nom} est noté « {blesses[nom]} »")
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

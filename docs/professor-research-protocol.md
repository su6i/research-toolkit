# Professor Research Protocol
# Pour : amir-cli apply phd + lettre de motivation + email candidature

Ce document décrit le protocole obligatoire de recherche sur un superviseur
avant d'écrire tout email de candidature PhD ou lettre de motivation.

---

## Pourquoi ce protocole existe

Un email générique ("vos travaux sur le RL et les marchés...") ne se distingue pas.
Un email qui cite un article précis publié il y a 6 mois montre :
1. Que tu as vraiment lu les travaux
2. Que tu sais articuler la connexion entre tes compétences et leur agenda de recherche
3. Que tu n'es pas en train d'envoyer le même email à 50 personnes

---

## Étape 1 — Identifier le superviseur

Sources (dans l'ordre) :
1. Page du laboratoire / département (la plus fiable)
2. Page personnelle du chercheur
3. Google Scholar : `scholar.google.com/citations?user=<ID>&sortby=pubdate`
4. DBLP : `dblp.org/search?q=<NOM>`
5. ArXiv : `arxiv.org/search/?searchtype=author&query=<NOM>`

Données à collecter :
- Nom complet + titre (Pr., MCF HDR, Maître de conférences...)
- Genre → salutation correcte (Monsieur / Madame + NOM DE FAMILLE)
- Email institutionnel
- Laboratoire + institution

---

## Étape 2 — Collecter les publications (5 dernières années)

Requête Google Scholar (filtrer par date) :
```
scholar.google.com/citations?user=<ID>&hl=fr&sortby=pubdate
```

Pour chaque publication 2021–2026, noter :
- Titre exact
- Venue (journal ou conférence — NeurIPS/ICML/COLT/Math Finance/etc.)
- Année
- Co-auteurs principaux
- Résumé (abstract) — 2-3 phrases clés

Outil CLI disponible :
```bash
uv run python main.py scout --professor "Prénom NOM"
```

---

## Étape 3 — Analyser le chevauchement avec le profil du candidat

Profil de référence : `$HOME/@-Amir/Apply/2026-2027/context/search_profile.md`

CV PhD de référence : `$HOME/@-github/ApplyForge/templates/classic/CV_PhD_en.tex`

Pour chaque paper de l'étape 2, évaluer :

| Paper | Thème | Connexion avec le profil | Force (1-5) |
|-------|-------|--------------------------|-------------|
| titre | mot-clés | comment ça relie à Amir | score |

Critères de connexion :
- **Directe** : même algorithme / même domaine (ex: MARL Finance ↔ MARL Finance)
- **Transverse** : même outil sur domaine différent (ex: multi-agent systems ↔ mean field games)
- **Bibliographique** : tu utilises leur livre / framework dans tes projets

Sélectionner **2-3 papers maximum** à citer dans l'email (plus = dilution).

---

## Étape 4 — Écrire l'email avec citations précises

### Structure obligatoire

```
[Salutation correcte : Monsieur/Madame NOM]

[Phrase d'accroche : programme / labo / thème en 1 ligne]

[Paragraphe 1 — Connexion théorique]
  → Citer 1-2 papers précis avec titre + venue + année
  → Expliquer en 2-3 phrases POURQUOI ce paper est le cadre de ta thèse

[Paragraphe 2 — Réalisations concrètes]
  → Projets / publications / stage en lien direct
  → Ne pas lister tout le CV — choisir ce qui relie à leur travail

[Phrase de conclusion — financement + pièces jointes]

[Signature avec Master Informatique, sushiant60@gmail.com]
```

### Règles d'écriture (issues de feedback réel)

- **Ne jamais répéter l'objet** dans le corps du message
- **Email signature** : toujours `sushiant60@gmail.com`, jamais `emasalari@gmail.com`
- **Diplôme** : toujours "Master Informatique", jamais "M2 Informatique"
- **Salutation** : toujours "Monsieur NOM" ou "Madame NOM" — jamais "Madame, Monsieur"
- **Pièces jointes** : ne mentionner que ce qui est RÉELLEMENT joint (CV + Relevés pour cold email)
- **Longueur** : 3 paragraphes max — email ≠ lettre de motivation

---

## Étape 5 — Enregistrer dans tracking.json

Après recherche, mettre à jour le champ `supervisor` dans
`$HOME/@-Amir/Apply/2026-2027/PhD-Search/found/<track>/tracking.json` :

```json
"supervisor": {
  "name": "Vianney Perchet",
  "gender": "M",
  "title": "Professeur",
  "salutation": "Monsieur Perchet",
  "email": "vianney.perchet@ensae.fr",
  "institution": "CREST / ENSAE Paris",
  "research_areas": ["Mean Field Games", "bandits", "game theory", "RL", "auctions"],
  "key_papers": [
    "Reinforcement Learning for Mean Field Games, with Applications to Economics (arXiv 2021)",
    "Adapting to game trees in zero-sum imperfect information games (ICML 2023)",
    "Stable matching with ties: Approximation ratios and learning (NeurIPS 2024)"
  ],
  "researched_date": "YYYY-MM-DD"
}
```

---

## Étape 6 — Vérification avant envoi (checklist)

- [ ] Salutation correcte (Monsieur/Madame + NOM DE FAMILLE)
- [ ] Au moins 1 paper récent (≤ 3 ans) cité avec titre exact + venue + année
- [ ] La connexion entre le paper et la thèse d'Amir est expliquée en 1-2 phrases
- [ ] Email signature : `sushiant60@gmail.com`
- [ ] Diplôme : "Master Informatique" (pas M2)
- [ ] Pièces jointes listées = pièces jointes réelles
- [ ] `supervisor` mis à jour dans `tracking.json`
- [ ] Pas d'"Objet :" répété dans le corps

---

## Exemple complet — Lehalle (CMAP/Polytechnique)

**Recherche effectuée le 2026-06-01**

Papers retenus :
1. *Improving RL algorithms: Towards optimal learning rate policies* — Mathematical Finance 34(2), 2024
   → RL convergence comme fixed-point problem → fondement théorique pour agents de trading stables
2. *Learning a functional control for high-frequency finance* — Quantitative Finance 22(11), 2022
   → contrôle fonctionnel appris = adaptation en temps réel aux dynamiques de liquidité
3. Book: *ML and Data Sciences for Financial Markets* — Cambridge UP, 2023
   → référence utilisée dans les pipelines de données financières d'Amir

Connexion : Amir → BiLSTM/CNN-BiLSTM financier + MARL multi-agents → Lehalle → RL optimal + HFT control

---

## Exemple complet — Perchet (CREST/ENSAE)

**Recherche effectuée le 2026-06-01**

Papers retenus :
1. *RL for Mean Field Games, with Applications to Economics* — arXiv 2021
   → MARL + MFG + économie = exactement la proposition de thèse d'Amir
2. *Adapting to game trees in zero-sum imperfect information games* — ICML 2023
   → jeux compétitifs à information partielle → modélisation du marché comme environnement adversarial
3. *Stable matching with ties: Approximation ratios and learning* — NeurIPS 2024
   → matching markets avec apprentissage → allocation dynamique de portefeuille

Connexion : Amir → MARL portfolio optimization → Perchet → MFG + zero-sum games + matching with learning

---

## Intégration avec research_toolkit

Le module `scout` (`src/modules/professor_scout/`) automatise les étapes 1-2 :

```bash
# Rechercher un professeur automatiquement
uv run python main.py scout --professor "Vianney Perchet"

# Chercher des papers sur ArXiv
uv run python main.py query "mean field games reinforcement learning" --source arxiv --metric published_at --limit 20
```

**Roadmap** : ajouter une commande `scout --overlap <professor> <profile.md>` qui
automatise l'étape 3 (analyse de chevauchement) en comparant les papers du professeur
avec le profil du candidat via LLM.

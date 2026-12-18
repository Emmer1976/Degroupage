# pdf-logistique — Dégroupage

Application qui lit un **bon à délivrer** (PDF de liste de dégroupage) et remplit automatiquement
le site de logistique Soget One : pour chaque ligne du PDF (un dossier), elle crée dans le dossier
de dépotage un **document d'annonce** (House bill of lading) avec sa **marchandise**
(référence, code conditionnement, quantité/colis, poids brut, marques, description), puis la valide.

Parcours : dépôt du PDF → extraction (OCR Mistral) → tableau de vérification modifiable →
bouton « Remplir le site » → navigateur headless (Playwright) → statut et capture d'écran par ligne.

## Fonctionner en local (sans déploiement)

### Prérequis

- Rien d'autre. **Pas de Docker, pas de serveur de base de données, pas de clé API, pas de droits
  administrateur.** Tout s'installe dans votre profil utilisateur.
- L'extraction des PDF est locale et gratuite (lecture directe du texte du PDF), et la base de
  données est un simple fichier SQLite créé automatiquement (`data/degroupage.db`).
- Une clé API Mistral n'est utile que pour les PDF scannés sans texte (repli OCR optionnel) :
  https://console.mistral.ai/api-keys

### 1. Récupérer le code

**Windows (le plus simple)** : sur la page du dépôt GitHub, bouton vert **Code** →
**Download ZIP** → clic droit sur le ZIP → *Extraire tout* → ouvrez le dossier extrait, puis le
dossier `pdf-logistique` qu'il contient.

Ou avec Git, dans Git Bash :

```bash
git clone https://github.com/Emmer1976/Degroupage.git
cd Degroupage/pdf-logistique
```

### 2. Windows : installation et lancement par scripts

Ouvrez **PowerShell** (touche Windows → tapez `powershell` → Entrée), puis placez-vous dans le
dossier `pdf-logistique` (adaptez le chemin, ou tapez `cd ` dans PowerShell et glissez-déposez le
dossier dans la fenêtre) :

```powershell
cd C:\Users\vous\Telechargements\Degroupage-main\pdf-logistique
powershell -ExecutionPolicy Bypass -File .\install-windows.ps1
```

L'installeur télécharge Python, les dépendances et Chromium (quelques minutes, une seule fois).
Ensuite, remplissez le fichier `.env` (voir plus bas), puis :

```powershell
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1
```

Deux fenêtres s'ouvrent : celle de l'API (laissez-la ouverte) et celle de l'interface. Quand
l'interface affiche `Local: http://localhost:3001`, ouvrez **http://localhost:3001** dans votre
navigateur. Pour arrêter : Ctrl+C dans les deux fenêtres PowerShell.

### 3. Mac / Linux : CLI Mistral

```bash
curl -fsSL https://mistral.ai/cli/install.sh | bash
bash tools/install.sh
```

Puis lancement avec `mistral dev` (Docker n'est pas nécessaire : la base est SQLite).

### 4. Configurer `.env`

Ouvrir le fichier `.env` à la racine de `pdf-logistique` et remplir :

```
LOGI_SITE_URL=https://logistics.sogetone.com
LOGI_SITE_LOGIN=votre-login-du-site
LOGI_SITE_PASSWORD=votre-mot-de-passe
```

`MISTRAL_API_KEY` peut rester vide : seule l'extraction de PDF scannés (rare) l'utilise.

### 5. Lancer (Mac / Linux)

```bash
mistral dev
```

Ouvrir **http://localhost:3001** dans le navigateur. La base SQLite et ses tables sont créées
automatiquement au premier lancement.

### 6. Utiliser

1. Déposez le PDF (bon à délivrer) — l'extraction affiche une ligne par dossier.
2. Vérifiez et corrigez les colonnes (la **référence marchandise** du site n'est pas dans le PDF :
   elle est préremplie avec le suffixe du dossier, à ajuster le cas échéant).
3. Cliquez **Remplir le site** : chaque ligne est créée sur le site l'une après l'autre.
4. Suivez le statut par ligne (saisi / échec + capture d'écran) — l'historique reste en bas de page.

## Mettre à jour le code

Le code est sur `github.com/Emmer1976/Degroupage`. Après toute modification : `bash tools/install.sh`,
`bun run check`, puis `git commit` et `git push`.

## Notes techniques

- Le parseur du bon à délivrer est dans `apps/api/src/api/extract.py` (colonnes fixes, code
  conditionnement déduit du libellé : CAISSE→CS, PALETTE→PL, COLIS→PK, CARTON→CT).
- Les sélecteurs du site sont centralisés dans `apps/api/src/api/soget.py` (`SELECTORS`) : si le
  site change de mise en page, c'est le seul endroit à ajuster.
- Schéma de base : `packages/py/db/src/db/models/` + migration
  `packages/py/db/src/db/migrations/versions/degroupage_0001.py`.

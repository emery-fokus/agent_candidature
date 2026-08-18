# Agent de suivi de candidatures

Agent qui surveille la boîte iCloud d'Emery pour suivre ses candidatures Data
Analyst de bout en bout : détection des offres, filtrage de pertinence,
adaptation du CV, journalisation dans Google Sheets, et mise à jour du statut
selon les réponses reçues.

Le script fait **un cycle complet puis s'arrête** (pas de démon permanent) —
il est fait pour être relancé périodiquement via le Planificateur de tâches
Windows.

## 1. Installation

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. Configuration

```powershell
Copy-Item .env.example .env
```

Puis remplir `.env` :

### a. Clé API Anthropic
Créer une clé sur [console.anthropic.com](https://console.anthropic.com) →
`ANTHROPIC_API_KEY`. C'est une clé API facturée séparément de l'abonnement
Claude Code.

### b. Accès iCloud Mail (IMAP)
1. Aller sur [appleid.apple.com](https://appleid.apple.com) → Sécurité →
   "Mots de passe pour les applications" → générer un nouveau mot de passe.
2. Renseigner `ICLOUD_EMAIL` (adresse @icloud.com ou @me.com) et
   `ICLOUD_APP_PASSWORD` (le mot de passe généré, pas ton mot de passe Apple
   habituel — celui-ci ne fonctionne pas pour l'accès IMAP tiers).

### c. Google Sheets (compte de service)
1. Créer un projet sur [Google Cloud Console](https://console.cloud.google.com).
2. Activer l'API "Google Sheets API".
3. Créer un compte de service (IAM & Admin → Comptes de service), puis une
   clé JSON pour ce compte → télécharger le fichier et le placer à la racine
   du projet, ex. `service_account.json` → `GOOGLE_SERVICE_ACCOUNT_FILE`.
4. Créer une Google Sheet (ou utiliser une existante), copier son ID depuis
   l'URL (`https://docs.google.com/spreadsheets/d/<ID>/edit`) →
   `GOOGLE_SHEET_ID`.
5. **Partager la feuille** (bouton "Partager") avec l'adresse email
   `client_email` trouvée dans le fichier JSON du compte de service, en accès
   Éditeur.
6. `GOOGLE_SHEET_TAB` = nom de l'onglet à utiliser (créé automatiquement s'il
   existe déjà, avec l'en-tête si la feuille est vide).

### d. CV de base
Copier `CV_Emery_Fokwang.docx` (format **.docx**, pas PDF) dans
`cv_template/`. Le fichier doit contenir un paragraphe de titre "Profil" (ou
équivalent — ajustable via `CV_SECTION_PROFIL` dans `.env`) suivi du texte du
résumé, et un paragraphe de titre "Compétences" (`CV_SECTION_COMPETENCES`)
sous lequel les points forts seront insérés.

> Au premier essai réel, vérifie le CV généré dans `output/` — si les
> sections ne sont pas repérées (noms de titres différents dans ton CV
> réel), ajuste `CV_SECTION_PROFIL`/`CV_SECTION_COMPETENCES` dans `.env`.

### e. Modèles Claude
Deux modèles distincts sont utilisés, chacun réglé pour sa tâche :
- `CLAUDE_MODEL_CLASSIFICATION` (défaut `claude-haiku-4-5-20251001`) — classification des mails et matching mail↔candidature : tâches simples à sortie structurée, où un modèle plus léger suffit.
- `CLAUDE_MODEL` (défaut `claude-sonnet-5`) — génération du contenu du CV adapté : demande davantage de qualité rédactionnelle.

### f. Mots-clés et zone géographique
`RELEVANCE_KEYWORDS` et `ALLOWED_REGION` ont des valeurs par défaut
raisonnables dans `.env.example`, à ajuster si besoin.

## 3. Tester la classification (sans IMAP/Sheets/CV)

Avec seulement `ANTHROPIC_API_KEY` renseigné :

```powershell
python test_classifier.py
```

Envoie 5 mails d'exemple (`tests/fixtures/`) à Claude et affiche la
classification JSON obtenue pour chacun — permet de valider le prompt avant
de brancher les vrais identifiants IMAP/Sheets.

## 4. Premier run manuel

Une fois tous les identifiants renseignés et le CV placé dans
`cv_template/` :

```powershell
python main.py
```

Vérifier :
- les lignes ajoutées/mises à jour dans le Google Sheet
- les CV générés dans `output/`
- l'absence d'erreurs dans la sortie console

## 5. Planifier l'exécution (Windows Task Scheduler)

Une fois le run manuel validé, programmer une exécution périodique (ex.
toutes les 15 minutes). La sortie est redirigée vers `agent.log` (Task
Scheduler n'a pas de console attachée) :

```powershell
$projectDir = "$PWD"
$pythonExe = Join-Path $projectDir ".venv\Scripts\python.exe"
$mainScript = Join-Path $projectDir "main.py"
$logFile = Join-Path $projectDir "agent.log"

$argument = "/c `"`"$pythonExe`" `"$mainScript`" >> `"$logFile`" 2>&1`""
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $argument -WorkingDirectory $projectDir
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName "AgentSuiviCandidatures" -Action $action -Trigger $trigger -Settings $settings
```

Pour surveiller/gérer la tâche :

```powershell
Get-Content agent.log -Tail 50                                    # dernières lignes du log
Get-ScheduledTaskInfo -TaskName "AgentSuiviCandidatures"           # dernière/prochaine exécution, code retour
Unregister-ScheduledTask -TaskName "AgentSuiviCandidatures" -Confirm:$false   # supprimer la tâche
```

## Architecture

| Fichier | Rôle |
|---|---|
| `main.py` | Orchestrateur : un cycle = relève les mails, classifie, met à jour CV + Sheet |
| `config.py` | Chargement de `.env` |
| `mail_client.py` | Lecture IMAP (iCloud) |
| `classifier.py` | 1 appel Claude par mail : type + extraction + pertinence |
| `matcher.py` | Relie un mail de confirmation/réponse à une candidature suivie |
| `state_store.py` | SQLite local : dédup des mails traités + suivi des candidatures (source de vérité pour les numéros de ligne du Sheet) |
| `sheets_client.py` | Append/update dans Google Sheets |
| `cv_adapter.py` | Génère le contenu adapté (Claude) et édite le `.docx` |

Le Sheet a 6 colonnes : Entreprise, Poste, Date, Statut, Lien offre, CV
adapté. Statuts possibles : `offre repérée` → `postulé` → `entretien` ou
`refus`.

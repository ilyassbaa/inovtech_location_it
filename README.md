# InovTech - Location Matériel IT (`inovtech_location_it`)

Module Odoo 20 Community de gestion des contrats de location de matériel informatique B2B pour l'entreprise InovTech.
Projet ERP, ENSA Khouribga, filière MGSI, 2026-2027.

## Équipe
- Mohamed El Amine Jayed : environnement local, données, Git
- Yassine Lhamidi
- Ilyass Bahri
- Yahya Ahbala

## Prérequis
- **Odoo 20 Community** installé sur votre machine (Windows ou Linux)
- **Git** installé (https://git-scm.com)
- Applications Odoo : Contacts, Ventes, Achats, Inventaire, Facturation/Comptabilité

## Installation sur votre propre PC

### 1. Choisir un dossier pour les modules personnalisés
Créez un dossier **hors** du dossier d'installation d'Odoo (pour éviter les problèmes de droits administrateur), par exemple :
- Windows : `C:\odoo_custom`
- Linux : `/opt/odoo_custom` ou `~/odoo_custom`

### 2. Cloner le dépôt dans ce dossier
```bash
cd C:/odoo_custom          # ou votre dossier
git clone https://github.com/ilyassbaa/inovtech_location_it.git
```
Vous devez obtenir : `C:\odoo_custom\inovtech_location_it\__manifest__.py`

### 3. Déclarer ce dossier dans la configuration d'Odoo
1. Ouvrez le fichier `odoo.conf` **en tant qu'administrateur** :
   - Windows : `C:\Program Files\Odoo 20.0.XXXXXXXX\server\odoo.conf`
   - Linux : `/etc/odoo/odoo.conf`
2. À la fin de la ligne `addons_path`, ajoutez une virgule puis **le chemin de VOTRE dossier** :
   ```
   addons_path = C:\Program Files\Odoo 20.0.XXXXXXXX\server\odoo\addons,C:\odoo_custom
   ```
3. Enregistrez.

> Ce fichier est propre à chaque PC : chaque membre fait cette étape une seule fois sur sa machine. Il n'est pas versionné dans Git.

### 4. Redémarrer Odoo
- Windows : `Win + R` → `services.msc` → **odoo-server-20.0** → clic droit → **Redémarrer**
- Linux : `sudo systemctl restart odoo`

### 5. Créer la base de données
Allez sur http://localhost:8069/web/database/manager et créez une base nommée `InovTECH` (cochez les données de démonstration pour un test).

### 6. Installer le module
1. Activez le mode développeur : http://localhost:8069/odoo/apps?debug=1
2. Cliquez sur **Mettre à jour la liste des applications**.
3. Retirez le filtre « Applications », recherchez `inovtech`, puis cliquez sur **Activer**.

## Données de l'entreprise
Les clients et articles des TP ont été exportés d'Odoo Online en CSV puis importés dans la base locale.
Entrepôts : **InovTech Central Hub** (ICH) et **InovTech North Hub** (INH), réception et livraison en 3 étapes.

## Remarque Odoo 20
Les droits d'accès utilisent le fichier `security/ir.access.csv` (le format `ir.model.access.csv` des versions précédentes n'est plus reconnu).

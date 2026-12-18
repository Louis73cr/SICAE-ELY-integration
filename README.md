<p align="center">
  <img src="custom_components/sicae_ely/brand/icon.png" width="140" alt="SICAE-ELY">
</p>

<h1 align="center">SICAE-ELY — intégration Home Assistant</h1>

<p align="center">
  Consommation électrique <b>Linky</b> et <b>tout l'historique</b> disponible depuis
  l'espace client <a href="https://espaceclient.sicae-ely.fr/sc/">SICAE-ELY</a>.
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge" alt="HACS Custom"></a>
  <img src="https://img.shields.io/github/v/release/Louis73cr/SICAE-ELY-integration?style=for-the-badge" alt="Release">
  <img src="https://img.shields.io/github/downloads/Louis73cr/SICAE-ELY-integration/total?style=for-the-badge&label=installs&color=success" alt="Installs">
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.11%2B-049CDB?style=for-the-badge&logo=home-assistant&logoColor=white" alt="HA">
</p>

> ⚠️ **Intégration communautaire non officielle** — aucun lien avec la SICAE-ELY. Usage personnel, pour son propre compte.

---

## ✨ Fonctionnalités

Chaque contrat (PRM) est une entrée de l'intégration, avec son propre appareil. Plusieurs contrats sur le même compte : ajoute l'intégration une fois par contrat.

| Entité | Type | Détail |
| --- | --- | --- |
| Index | `sensor` (kWh) | index du compteur, utilisable dans le tableau Énergie |
| Consommation dernier jour | `sensor` (kWh) | dernier jour disponible (J-1) |
| Consommation mois en cours | `sensor` (kWh) | |
| Consommation mois précédent | `sensor` (kWh) | l'attribut `historique` contient tous les mois depuis l'ouverture du compte |
| Puissance max dernier jour | `sensor` (kVA) | l'attribut `heure` donne l'heure du pic |
| Puissance souscrite | `sensor` (kVA) | diagnostic |
| Compteur Linky | `sensor` | diagnostic : n° compteur, mode TIC, courbe de charge, calendriers… |

### 📈 Historique complet

Au premier démarrage, **tout l'historique** du portail est importé dans les statistiques long terme de Home Assistant :

| Statistique | Détail |
| --- | --- |
| `sicae_ely:<prm>_consommation` | kWh **horaires** si la courbe de charge est activée, **journaliers** avant son activation (ou si elle ne l'est pas) |
| `sicae_ely:<prm>_puissance_max` | puissance max **journalière** (kVA) |

Ajoute `sicae_ely:<prm>_consommation` dans **Paramètres → Tableaux de bord → Énergie → Consommation du réseau** pour voir tout l'historique.

L'import initial prend quelques minutes par contrat (en tâche de fond), puis l'intégration ne récupère que les nouveaux jours, toutes les **30 minutes**. Les données du portail sont publiées à **J-1**.

> ℹ️ Pour avoir l'historique **heure par heure**, la courbe de charge doit être activée sur ton compteur : espace client → *Informations Linky* → *Activer l'enregistrement de la courbe de charge*. Sans elle, la consommation reste journalière.

---

## 📦 Installation

### Via HACS / Marketplace (recommandé)

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Louis73cr&repository=SICAE-ELY-integration&category=integration)

1. Clique le bouton ci‑dessus **ou** : HACS / Marketplace → menu ⋮ (haut‑droite) → **Dépôts personnalisés**
2. URL : `https://github.com/Louis73cr/SICAE-ELY-integration` — catégorie : **Integration**
3. Ouvre **SICAE-ELY** dans la liste → **Télécharger**
4. **Redémarre** Home Assistant

### Manuelle

Copie le dossier `custom_components/sicae_ely/` dans le dossier `config/custom_components/` de ton Home Assistant, puis redémarre.

---

## ⚙️ Configuration

[![Ajouter l'intégration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=sicae_ely)

*Paramètres → Appareils et services → **Ajouter une intégration** → « SICAE-ELY »*, puis saisis **l'identifiant et le mot de passe** de ton espace client.

Choisis ensuite le **contrat** (PRM) à suivre. Pour suivre un **deuxième contrat**, ajoute l'intégration une nouvelle fois avec les mêmes identifiants : seuls les contrats pas encore configurés sont proposés.

> ℹ️ Le portail n'accepte **qu'une session ouverte à la fois** par compte. L'intégration se connecte, récupère les données puis **se déconnecte** à chaque mise à jour : le site reste utilisable dans ton navigateur entre deux mises à jour. Si la configuration échoue avec « Connexion impossible », déconnecte-toi du site SICAE-ELY dans ton navigateur puis réessaie.

---

## 🛠️ Fonctionnement

Le portail SICAE-ELY (Pracdis.SC, ASP.NET WebForms) n'a pas d'API : les données sont lues dans les graphiques des pages *Consommations quotidiennes*, *Puissances maximum*, *Consommations mensuelles*, *Courbe de charge annuelle* et *Informations Linky*, en naviguant mois par mois comme le ferait un navigateur.

---

## 📊 Adoption

**Nombre d'installations** — deux sources :

- 🔢 Badge **installs** (en haut) : téléchargements cumulés de l'asset `.zip` comptés par GitHub (installations + mises à jour).
- 📈 **HA Analytics** (installs actifs réels) : [analytics.home-assistant.io/custom_integrations](https://analytics.home-assistant.io/custom_integrations/) → cherche le domaine `sicae_ely`. Agrégé depuis les instances ayant activé les statistiques, mis à jour chaque semaine (apparaît dès qu'il y a assez d'installs).

### Intérêt dans le temps (⭐ GitHub)

<p align="center">
  <a href="https://star-history.com/#Louis73cr/SICAE-ELY-integration&Date">
    <img src="https://api.star-history.com/svg?repos=Louis73cr/SICAE-ELY-integration&type=Date" width="600" alt="Star History Chart">
  </a>
</p>

---

## 🤝 Contribuer

Les contributions sont les bienvenues !

- 🐛 **Bug ou problème** : ouvre une [issue](https://github.com/Louis73cr/SICAE-ELY-integration/issues) avec ta version de Home Assistant et les logs (`custom_components.sicae_ely`).
- 💡 **Idée de fonctionnalité** : ouvre une issue pour en discuter avant de coder.
- 🔧 **Pull request** : forke le dépôt, crée une branche, puis ouvre une PR vers `main`. Je relis et valide chaque PR avant de l'intégrer.

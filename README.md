# Z-Anatomy Add-ons

| Add-on       | Description                                                                 | Fonctionnalités Clés                                                                 | Installation                     | Usage                          | Compatibilité  |
|--------------|-----------------------------------------------------------------------------|--------------------------------------------------------------------------------------|----------------------------------|--------------------------------|----------------|
| **Z-Cross**  | Gestion des plans de coupe et sections.                                    | Node-group pour matériaux, plans nommés, support collections/objets.                | `.zip` → `Edit > Preferences`    | Panneau **Z-Anatomy** (N)      | Blender 2.80+  |
| **Z-Def**    | Synchronise l'éditeur de texte avec l'objet actif.                         | Synchronisation temps réel, intégration UI.                                          | `.zip` → Installer → Activer     | Case à cocher dans **Z-Anatomy** | Blender 4.5+   |
| **Z-Family** | Synchronise texte + sélection automatique des enfants.                     | Sync texte, sélection récursive, toggle UI.                                          | `.zip` → Installer → Activer     | Cases à cocher dans **Z-Anatomy** | Blender 4.5+   |
| **Z-Mirror** | Active/désactive les modificateurs "Mirror" pour les collections.           | 10 collections max, cases à cocher, temps réel.                                      | `.zip` → Installer → Activer     | Panneau **Z-Anatomy** (N)      | Blender 2.80+  |
| **Z-Label**  | Crée des étiquettes (texte + lignes) pour l'annotation.                    | Positionnement auto, hooks, conversion delta.                                         | `.zip` → Installer → Activer     | Boutons dans **Z-Anatomy**     | Blender 2.80+  |
| **Z-Label2** | Convertit des objets existants en étiquettes.                              | Réutilisation d'objets, intégration rapide.                                          | `.zip` → Installer → Activer     | Panneau **Z-Anatomy**          | Blender 2.80+  |
| **Z-List**   | Copie les noms des objets sélectionnés.                                    | Export rapide pour docs/scripts.                                                      | `.zip` → Installer → Activer     | Bouton dans **Z-Anatomy**       | Blender 2.80+  |
| **Z-Sync**   | Synchronise visibilité rendu/vue 3D.                                       | Toggle global, mise à jour instantanée.                                              | `.zip` → Installer → Activer     | Case à cocher dans **Z-Anatomy** | Blender 2.80+  |
| **Z-Translate** | Traduction des noms d'objets et données.                                | Changement de langue, import/export.                                                 | `.zip` → Installer → Activer     | Panneau **Z-Anatomy**          | Blender 2.80+  |
| **Z-Wiki**   | Télécharge des articles Wikipedia dans Blender.                             | Intégration directe dans l'éditeur de texte.                                         | `.zip` → Installer → Activer     | Champ de recherche dans **Z-Anatomy** | Blender 2.80+  |
| **Z-BONUS**  | Crée des collections avec une propriété personnalisée 'NAVID'.              | Création en masse via liste, propriété 'NAVID' automatique, interface intuitive.     | `.zip` → Installer → Activer     | Onglet **Create collections** dans **Z-Anatomy** | Blender 4.5+   |

**Licence** : [CC-BY-SA 4.0](LICENSE)
**Auteurs** : Marcin Zieliński, Gauthier Kervyn

## Organisation du dépôt

- Chaque add-on a son dossier de sources : `Z-Export/` contient `Z-Export.py`, son `.blend` d'exemple éventuel et son `_Readme.md`.
- Les `.zip` à la racine sont les fichiers à installer dans Blender (Edit > Preferences > Add-ons > Install from Disk). Ils sont fabriqués à partir des dossiers par `python make_zips.py` : modifier le dossier, puis relancer le script (un zip n'est réécrit que si un de ses fichiers a changé).
- L'historique de chaque fichier est gardé par git : inutile de garder des copies de sauvegarde (`v1.18.0/`, `.blend1`...).
- Le dossier `Outils/` contient des outils autour des add-ons, par exemple `Exporter en FBX (arrière-plan).bat` : glisser un .blend dessus pour exporter tous les systèmes sans ouvrir Blender (voir `Outils/LISEZMOI.md`).

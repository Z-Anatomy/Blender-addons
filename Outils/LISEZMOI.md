# Outils

## Exporter en FBX (arrière-plan).bat

Exporte tous les systèmes d'un .blend en FBX **sans ouvrir la fenêtre de Blender**. C'est le même travail que les boutons « 2. Prepare export » puis « 4. Export all » de Z-Export, mais :
- rien n'est affiché en 3D : pas de plantage de la carte graphique sur les gros modèles ;
- il suffit de lancer l'export et de revenir plus tard.

**Utilisation** : glisser le fichier .blend sur `Exporter en FBX (arrière-plan).bat`. Une fenêtre noire affiche la progression. Ne pas la fermer avant « Fini ».

- **Si on glisse le .blend original**, l'outil le prépare d'abord (enregistrement de l'original, copie `_Export`, miroirs, lignes épaissies, renommage en codes), puis exporte.
- **Si on glisse une copie `_Export` déjà préparée**, il exporte seulement.
- **Dossier de destination** : celui retenu au dernier export (champ « Folder » de Z-Export). À défaut, `Exported fbx` à côté du .blend.
- **Fichiers exportés** : ceux cochés la dernière fois dans la fenêtre « 4. Export all ». « Plans de coupe » est décoché par défaut.
- **Rapport** : `<nom du blend> - rapport export.txt`, à côté du .blend. Il donne la liste des FBX, le nombre d'objets et la durée de chacun.

**Avant de l'utiliser** :
- Fermer Blender s'il a le même fichier ouvert : le modèle humain préparé occupe plus de 30 Go de mémoire.
- Corriger d'abord les erreurs dans Blender (« 1. Check », « 1b. Fix small errors », « 1c. Clean group transforms »), puis enregistrer.
- Si Blender n'est pas installé dans `C:\Program Files\Blender Foundation\Blender 5.1\`, modifier la ligne `set "BLENDER=..."` du .bat (clic droit > Modifier).

L'add-on Z-Export utilisé est celui installé dans Blender. S'il ne l'est pas, c'est celui de ce dépôt (`Z-Export/Z-Export.py`).

# Archives de manifestes

`publish-to-site.py` dépose ici une copie de chaque manifeste publié,
sous le nom `manifest-<version>.txt`. C'est une archive de référence
(audit, comparaison, preuve de ce qui a été signé et quand).

Le client Plop OS ne lit **jamais** ce dossier : il ne suit que le
`manifest.txt` à la racine, et il refuse tout manifeste dont le
`version-code` est inférieur ou égal à celui du kernel courant
(anti-rejeu). Republier un ancien manifeste ici ne permet donc aucun
retour arrière ; le retour arrière passe par l'emplacement A/B local.

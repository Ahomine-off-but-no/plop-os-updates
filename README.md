# Plop OS — serveur de mise à jour (GitHub Pages)

Dépôt statique prêt à pousser sur GitHub Pages pour servir les mises à
jour signées de Plop OS : un manifeste texte signé RSA-2048
(PKCS#1 v1.5, SHA-256) et le paquet kernel qu'il décrit. Le format du
manifeste, la signature et le modèle de sécurité sont documentés dans le
dépôt Plop : `tools/update-server/README.md` (client :
`os/drivers/update.plop`). Ce README-ci ne couvre que l'hébergement
Pages et la procédure de publication.

**État actuel : aucune version publiée.** `manifest.txt` et
`plop-kernel-<version>.bin` n'existent pas encore dans ce dépôt, et
c'est normal : ils sont **générés** par `publish-to-site.py` (qui
appelle `publish.py publish` du dépôt Plop). Il n'y a volontairement
aucun faux manifeste signé ici. `version.json` est un placeholder
(`"published": false`) que le script régénère à chaque publication ;
`index.html` l'affiche, donc aucune empreinte n'est codée en dur dans
la page.

## Arborescence

```
index.html            page publique (version, empreintes via version.json)
404.html              page d'erreur simple
version.json          généré par publish-to-site.py (placeholder au départ)
manifest.txt          GÉNÉRÉ, signé — à la racine, c'est l'endpoint client
plop-kernel-X.Y.Z.bin GÉNÉRÉ, paquet décrit par le manifeste
releases/             archive manifest-<version>.txt de chaque publication
publish-to-site.py    script de publication (stdlib, n'exécute pas git)
.nojekyll             désactive Jekyll : fichiers servis tels quels
_headers              IGNORÉ par GitHub Pages (voir Limites) ; utile si
                      le dossier déménage chez Netlify/Cloudflare Pages
.gitignore            clés privées et temporaires, jamais commités
```

## 1. Créer le dépôt GitHub et activer Pages (à faire toi-même)

Rien de tout ça n'a été fait pour toi : aucun compte, aucun push.

1. Sur github.com, crée un dépôt **public** (Pages sur dépôt privé
   demande un plan payant), par exemple `plop-updates`. Ne coche pas
   « Add a README » : ce dossier a déjà le sien.
2. Dans ce dossier, le dépôt git local est déjà initialisé
   (`git init -b main`, aucun commit, aucune identité configurée :
   c'est à toi de committer avec ton identité). Relie-le et pousse :

   ```sh
   cd ~/workspace/plop-update-site
   git add -A
   git commit -m "Serveur de mise a jour Plop OS"
   git remote add origin https://github.com/<utilisateur>/<depot>.git
   git push -u origin main
   ```

   (Si `git init` n'avait pas été fait — dossier recopié ailleurs —
   lance d'abord `git init -b main`.)
3. Sur GitHub : dépôt → **Settings → Pages** → *Build and deployment* :
   source **Deploy from a branch**, branche **`main`**, dossier
   **`/ (root)`**, Save.
4. Après 1 à 2 minutes, le site est en ligne à :

   ```
   https://<utilisateur>.github.io/<depot>/
   https://<utilisateur>.github.io/<depot>/manifest.txt   <- endpoint client
   ```

## 2. Pointer Plop OS sur ce serveur

Dans PlopFS, fichier `UPDATE.CFG` :

```
endpoint https://<utilisateur>.github.io/<depot>/manifest.txt
auto 1
```

`auto 1` = vérification une fois par boot quand le réseau est en
ligne, jamais d'installation automatique. Sans ce fichier, le client
garde l'endpoint de développement `http://10.0.2.2:8765/manifest.txt`.

**URL du paquet : relative au manifeste.** Le manifeste signé contient
`url plop-kernel-<version>.bin` (nom seul, sans slash) ; le client le
résout par rapport au répertoire du manifeste. Conséquence : le
manifeste signé reste valable si le dépôt change de nom, si
l'utilisateur GitHub change, ou si un domaine personnalisé est branché
plus tard — rien à re-signer. C'est pour ça que `publish-to-site.py`
passe `--url plop-kernel-<version>.bin` à `publish.py` plutôt qu'un
`--base /<depot>` ou une URL absolue figée dans la signature.

## 3. Publier une version

Prérequis, une seule fois : la clé de production. La clé embarquée
actuelle du client est une clé de **TEST** dont la privée a été
détruite ; rotation obligatoire avant toute diffusion réelle
(procédure complète dans `tools/update-server/README.md` du dépôt
Plop, résumé en §4 ci-dessous). La clé privée vit **hors de ce dépôt**
(ex. `~/plop-update-private.json`, permissions 0600) et n'y entre
jamais : `.gitignore` bloque `*private*.json`, `*.pem`, `*.key`, et
`publish-to-site.py` refuse de tourner si la clé passée en argument
est dans le dépôt ou si un fichier ressemblant à une clé privée s'y
trouve déjà.

Chaque version :

```sh
cd ~/workspace/plop-update-site
python3 publish-to-site.py \
    --kernel ~/workspace/plop/plop-kernel.bin \
    --version 0.14.0 \
    --notes "Bureau, reseau, correctifs" \
    --private ~/plop-update-private.json \
    --public ~/plop-update-public.json
```

Le script, dans l'ordre : refuse si la clé est dans le dépôt ; appelle
`../plop/tools/update-server/publish.py publish` avec l'URL relative
(chemin réglable par `--publish-py`) ; vérifie manifeste + paquet avec
`publish.py verify` **avant** de toucher au dépôt (avec `--public`,
c'est la vraie clé publique du keygen ; sans, la publique est dérivée
de la privée et verify ne prouve que la cohérence interne) ; copie
`manifest.txt` et `plop-kernel-<version>.bin` à la racine, archive
`releases/manifest-<version>.txt`, régénère `version.json` ; affiche
les empreintes et les commandes git. Il n'exécute **aucune** commande
git. Ensuite, toi :

```sh
git add -A
git commit -m "Plop OS 0.14.0"
git push
```

Notes : notes ASCII une ligne ≤ 240 caractères ; paquet = kernel
bare-metal plat ≤ 960 Kio (limite client) ; `version-code` doit être
strictement supérieur au kernel courant des machines cibles, sinon
refus anti-rejeu côté client. Les anciens `plop-kernel-*.bin` restent
à la racine tant que tu ne les retires pas à la main (ils ne gênent
pas : seul le manifeste courant y fait référence ; les retirer casse
juste le téléchargement direct des vieilles versions depuis la page).

## 4. Rotation de clé (résumé)

Détail complet : `tools/update-server/README.md` du dépôt Plop, section
« Rotation de clé ». En bref : générer la nouvelle paire ; publier une
version intermédiaire signée par l'**ancienne** clé dont le kernel
embarque la **nouvelle** clé publique ; signer les versions suivantes
avec la nouvelle ; détruire l'ancienne privée. Pas de révocation à
distance : si une clé est compromise avant rotation, réinstaller
depuis l'ISO avec un kernel portant la nouvelle clé. Le `key-id` du
manifeste doit égaler celui de la clé embarquée, sinon le client
refuse avant même de vérifier la signature.

## 5. Limites GitHub Pages — à lire avant de promettre quoi que ce soit

- **Aucun en-tête HTTP personnalisé.** GitHub Pages ignore `_headers`
  (fichier Netlify/Cloudflare) et ne propose aucun réglage
  d'en-têtes. Le `Cache-Control: no-cache` souhaité sur
  `manifest.txt` est donc **impossible ici**. Le CDN de Pages sert les
  fichiers avec son cache par défaut (~10 minutes, `max-age=600`
  typiquement) : après un push, un client peut encore voir l'ancien
  manifeste pendant quelques minutes. Ce n'est pas un trou de
  sécurité — l'ancien manifeste est authentique et l'anti-rejeu
  (`version-code` strictement croissant) empêche tout retour arrière —
  juste un délai de propagation. Le paquet, lui, a un nom versionné :
  jamais de contenu différent sous le même nom.
- **HTTPS forcé, pas de repli HTTP.** Pages redirige `http://` vers
  `https://`, et le client Plop OS ne suit pas les redirections. Il
  faut donc donner l'URL `https://` exacte dans `UPDATE.CFG`, et
  l'URL exacte des fichiers (pas d'URL de dossier qui redirigerait).
  `Content-Length` est bien servi par Pages pour les fichiers
  statiques, comme le client l'exige.
- **Chaîne TLS : le point qui peut coincer.** Le client Plop v0.14
  parle TLS 1.3 et 1.2 et valide la chaîne vers la racine ISRG
  (Let's Encrypt) embarquée, ou vers une racine importée `ROOT.DER`.
  La chaîne servie par GitHub Pages dépend du domaine : `*.github.io`
  et les domaines personnalisés n'ont pas forcément la même autorité
  (Let's Encrypt ou DigiCert selon le cas et l'époque), et GitHub peut
  en changer sans préavis. **Si la racine servie n'est pas l'ISRG
  embarquée, la validation TLS échouera et le client ne téléchargera
  rien du tout.** La signature du manifeste reste la racine de
  confiance pour l'*intégrité* (un manifeste forgé est rejeté même en
  HTTP clair), mais elle ne sert à rien si le transport refuse de
  livrer le fichier : intégrité ≠ disponibilité. Et comme Pages force
  HTTPS, il n'y a pas de repli HTTP sur cet hébergeur. Si la chaîne ne
  valide pas, deux sorties : importer la racine servie comme
  `ROOT.DER` dans PlopFS, ou héberger ce même dossier ailleurs
  (Netlify/Cloudflare Pages lisent `_headers` et servent du Let's
  Encrypt ; un hébergeur statique quelconque convient, voir
  `tools/update-server/README.md`). À vérifier en conditions réelles
  dès le premier push, avant d'annoncer l'endpoint.
- **Tailles.** Fichier < 100 Mio par fichier côté GitHub : le paquet
  client fait ≤ 960 Kio, très en dessous. Dépôt ~1 Gio et bande
  passante ~100 Gio/mois en limites « souples » GitHub : largement
  assez pour des kernels de moins d'1 Mio.
- **Déploiement.** Chaque push sur `main` redéploie tout le site
  (1 à 2 minutes en général). Pas de déploiement partiel, pas
  d'environnement de préproduction : ce qui est poussé est public.
  D'où la vérification `publish.py verify` dans le script, avant copie.

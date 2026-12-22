#!/usr/bin/env python3
"""Publie une version Plop OS dans ce dépôt GitHub Pages (localement).

Appelle ../plop/tools/update-server/publish.py pour signer le manifeste,
copie manifeste + paquet à la racine du dépôt, archive le manifeste dans
releases/, régénère version.json (lu par index.html), puis vérifie le
résultat avec publish.py verify. N'exécute AUCUNE commande git : les
commandes add/commit/push sont affichées pour être lancées à la main.

Choix d'URL : relative au manifeste ("plop-kernel-<version>.bin", sans
slash). Le client Plop OS résout un nom relatif par rapport au répertoire
du manifeste, donc le manifeste signé reste valable quel que soit le nom
du dépôt, l'utilisateur GitHub ou un futur domaine personnalisé — rien à
re-signer en cas de déménagement. C'est plus robuste qu'un --base
/<depot> ou une URL absolue https://<utilisateur>.github.io/... figée
dans la signature.

Stdlib Python uniquement.
"""

import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SITE = Path(__file__).resolve().parent
DEFAULT_PUBLISH_PY = SITE.parent / "plop" / "tools" / "update-server" / "publish.py"

# Motifs qui ne doivent jamais se retrouver dans le dépôt (clé privée).
FORBIDDEN = re.compile(r"(private.*\.json|\.pem|\.key|\.p12|\.pfx)$", re.I)


def fail(msg):
    print(f"REFUS : {msg}", file=sys.stderr)
    return 1


def parse_manifest(text):
    fields = {}
    for line in text.splitlines():
        if " " in line:
            key, value = line.split(" ", 1)
            fields[key] = value
    return fields


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kernel", required=True,
                    help="kernel bare-metal plat (plop build os/desktop.plop --bare-metal)")
    ap.add_argument("--version", required=True, help="ex. 0.14.0")
    ap.add_argument("--notes", default="", help="une ligne ASCII, <= 240 caractères")
    ap.add_argument("--channel", default="stable")
    ap.add_argument("--private", required=True,
                    help="clé privée de publication, HORS du dépôt (ex. ~/plop-update-private.json)")
    ap.add_argument("--public", default=None,
                    help="clé publique JSON pour verify (recommandé : celle du keygen). "
                         "Sans elle, la publique est dérivée de la privée : verify ne prouve "
                         "alors que la cohérence interne, pas que c'est la clé embarquée.")
    ap.add_argument("--site", default=str(SITE), help="racine du dépôt (défaut : dossier du script)")
    ap.add_argument("--publish-py", default=str(DEFAULT_PUBLISH_PY),
                    help="chemin de publish.py (défaut : ../plop/tools/update-server/publish.py)")
    args = ap.parse_args(argv)

    site = Path(args.site).resolve()
    kernel = Path(args.kernel).expanduser().resolve()
    private = Path(args.private).expanduser().resolve()
    publish_py = Path(args.publish_py).expanduser().resolve()

    if not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
        return fail(f"version {args.version!r} : format attendu majeur.mineur.patch")
    for label, path in (("kernel", kernel), ("clé privée", private),
                        ("publish.py", publish_py)):
        if not path.is_file():
            return fail(f"{label} introuvable : {path}")
    if not site.is_dir():
        return fail(f"dossier du dépôt introuvable : {site}")

    # Garde-fou principal : la clé privée ne doit jamais être dans le dépôt,
    # sinon un git add -A la pousserait sur GitHub.
    if private == site or site in private.parents:
        return fail(f"la clé privée {private} est DANS le dépôt {site}. "
                    "Déplace-la hors du dépôt (ex. ~/plop-update-private.json, 0600) "
                    "et relance. Rien n'a été écrit.")

    # Filet supplémentaire : aucun fichier ressemblant à une clé privée
    # déjà présent dans le dépôt (hors .git).
    suspects = [p for p in site.rglob("*")
                if p.is_file() and ".git" not in p.parts
                and FORBIDDEN.search(p.name)]
    if suspects:
        return fail("fichier(s) ressemblant à une clé privée déjà dans le dépôt : "
                    + ", ".join(str(p.relative_to(site)) for p in suspects)
                    + ". Retire-les du dépôt avant de publier. Rien n'a été écrit.")

    package_name = f"plop-kernel-{args.version}.bin"
    archive = site / "releases" / f"manifest-{args.version}.txt"
    if archive.exists():
        print(f"ATTENTION : {archive.relative_to(site)} existe déjà, il sera écrasé "
              "(même version republiée ? le client refusera un version-code "
              "inférieur ou égal au kernel courant).", file=sys.stderr)

    with tempfile.TemporaryDirectory(prefix="plop-publish-") as tmp:
        tmp = Path(tmp)
        # 1. Signer dans un dossier temporaire, URL relative au manifeste.
        cmd = [sys.executable, str(publish_py), "publish",
               "--kernel", str(kernel), "--version", args.version,
               "--notes", args.notes, "--channel", args.channel,
               "--private", str(private), "--out", str(tmp),
               "--url", package_name]
        print("+", " ".join(cmd))
        if subprocess.run(cmd).returncode != 0:
            return fail("publish.py publish a échoué, rien n'a été copié dans le dépôt.")

        manifest_bytes = (tmp / "manifest.txt").read_bytes()
        fields = parse_manifest(manifest_bytes.decode("ascii"))

        # 2. Vérifier comme le client le ferait, AVANT de toucher au dépôt.
        public = Path(args.public).expanduser().resolve() if args.public else None
        if public is None:
            doc = json.loads(private.read_text())
            public = tmp / "derived-public.json"
            public.write_text(json.dumps(
                {"label": doc.get("label", ""), "n": doc["n"], "e": doc["e"]}) + "\n")
            print("NOTE : --public non fourni, clé publique dérivée de la privée "
                  "pour verify (cohérence interne seulement). Pour prouver que "
                  "c'est la clé embarquée dans le kernel, passe le "
                  "update-public.json du keygen.")
        elif not public.is_file():
            return fail(f"clé publique introuvable : {public}")
        cmd = [sys.executable, str(publish_py), "verify",
               "--manifest", str(tmp / "manifest.txt"),
               "--public", str(public),
               "--package", str(tmp / package_name)]
        print("+", " ".join(cmd))
        if subprocess.run(cmd).returncode != 0:
            return fail("publish.py verify a échoué, rien n'a été copié dans le dépôt.")

        # 3. Copier dans le dépôt : racine + archive releases/.
        (site / "releases").mkdir(exist_ok=True)
        shutil.copyfile(tmp / "manifest.txt", site / "manifest.txt")
        shutil.copyfile(tmp / package_name, site / package_name)
        shutil.copyfile(tmp / f"manifest-{args.version}.txt", archive)

    # 4. Régénérer version.json (lu par index.html pour afficher version
    #    et empreintes ; aucune empreinte n'est codée en dur dans la page).
    version_doc = {
        "published": True,
        "version": fields["version"],
        "version-code": int(fields["version-code"]),
        "channel": fields.get("channel", args.channel),
        "package": package_name,
        "url": fields["url"],
        "size": int(fields["size"]),
        "sha256_package": fields["sha256"],
        "sha256_manifest": hashlib.sha256(manifest_bytes).hexdigest(),
        "key-id": fields["key-id"],
        "notes": fields.get("notes", ""),
        "published_utc": datetime.datetime.now(datetime.timezone.utc)
                           .strftime("%Y-%m-%d %H:%M UTC"),
    }
    (site / "version.json").write_text(
        json.dumps(version_doc, indent=1, ensure_ascii=False) + "\n")

    print()
    print(f"Publié localement dans {site} :")
    print(f"  manifest.txt                  (signé, key-id {fields['key-id']})")
    print(f"  {package_name}  ({fields['size']} octets, url relative {fields['url']})")
    print(f"  releases/manifest-{args.version}.txt  (archive)")
    print(f"  version.json                  (régénéré pour index.html)")
    print(f"  sha256 paquet   : {fields['sha256']}")
    print(f"  sha256 manifeste: {version_doc['sha256_manifest']}")
    print()
    print("Rien n'a été commité ni poussé. À lancer toi-même, quand tu es prêt :")
    print(f"  cd {site}")
    print("  git add -A")
    print(f'  git commit -m "Plop OS {args.version}"')
    print("  git push")
    print()
    print("Après le push, GitHub Pages redéploie en général en 1 à 2 minutes ;")
    print("le CDN peut encore servir l'ancien manifest.txt ~10 minutes (cache")
    print("par défaut de Pages, non réglable — voir README.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

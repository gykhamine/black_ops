"""Tables PostgreSQL (section 11.3, 21.7, 22.7, 23.7, 24.5, 25.7)."""
from django.db import models


class Domaine(models.Model):
    slug = models.SlugField(unique=True)
    client = models.CharField(max_length=32)
    env_hash = models.CharField(max_length=64)
    actif = models.BooleanField(default=True)


class Competence(models.Model):
    """Redéfinie en 24.5 : compétence découverte, pas un constructeur."""
    slug = models.SlugField(unique=True)
    types = models.JSONField(default=list)
    sacs = models.JSONField(default=list)
    cohesion = models.FloatField(default=0.0)
    statut = models.CharField(max_length=16, default="decouverte")
    empreinte = models.CharField(max_length=64, default="")


class TypeObjet(models.Model):
    slug = models.SlugField(unique=True)
    source = models.CharField(max_length=16, default="graine")
    statut = models.CharField(max_length=16, default="propose")


class VersionModele(models.Model):
    competence = models.ForeignKey(Competence, on_delete=models.CASCADE, related_name="versions")
    numero = models.PositiveIntegerField()
    mode = models.CharField(max_length=16, default="initial")
    parent = models.PositiveIntegerField(null=True, blank=True)
    chemin = models.CharField(max_length=512)
    empreinte = models.CharField(max_length=64)
    taille_octets = models.BigIntegerField()
    env_hash = models.CharField(max_length=64)
    score_eval = models.FloatField(null=True, blank=True)
    latence_p95_ms = models.FloatField(null=True, blank=True)
    statut = models.CharField(max_length=16, default="en_entrainement")
    socle = models.CharField(max_length=64, default="")
    score_socle = models.FloatField(null=True, blank=True)

    class Meta:
        unique_together = ("competence", "numero")


class Entrainement(models.Model):
    version = models.ForeignKey(VersionModele, on_delete=models.CASCADE, related_name="entrainements")
    parametres = models.JSONField(default=dict)
    metriques = models.JSONField(default=dict)
    debut = models.DateTimeField(auto_now_add=True)
    fin = models.DateTimeField(null=True, blank=True)
    statut = models.CharField(max_length=16, default="en_cours")
    journal = models.TextField(blank=True)


class JeuDonnees(models.Model):
    competence = models.ForeignKey(Competence, on_delete=models.CASCADE, related_name="datasets")
    numero = models.PositiveIntegerField()
    chemin = models.CharField(max_length=512)
    nb_exemples = models.IntegerField(default=0)
    empreinte = models.CharField(max_length=64)

    class Meta:
        unique_together = ("competence", "numero")


class Action(models.Model):
    id = models.CharField(max_length=255, primary_key=True)
    type = models.CharField(max_length=16)
    params = models.JSONField(default=list)
    effets = models.JSONField(default=list)
    env_hash = models.CharField(max_length=64)


class ActionCompetence(models.Model):
    competence = models.ForeignKey(Competence, on_delete=models.CASCADE)
    action = models.ForeignKey(Action, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("competence", "action")


class Client(models.Model):
    nom = models.CharField(max_length=32, unique=True)
    jeton_hash = models.CharField(max_length=64)
    actif = models.BooleanField(default=True)


class Cle(models.Model):
    cle = models.CharField(max_length=128, unique=True)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    canal = models.CharField(max_length=64)
    competence = models.ForeignKey(Competence, on_delete=models.CASCADE)


class Exclusion(models.Model):
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    action_ou_motif = models.CharField(max_length=255)


class Requete(models.Model):
    client = models.ForeignKey(Client, on_delete=models.CASCADE, null=True)
    cle = models.CharField(max_length=128, blank=True)
    entree = models.TextField()
    contexte = models.JSONField(default=dict)
    statut = models.CharField(max_length=16, default="ok")
    duree_ms = models.FloatField(default=0)
    cree_le = models.DateTimeField(auto_now_add=True)


class Tache(models.Model):
    requete = models.ForeignKey(Requete, on_delete=models.CASCADE, related_name="taches")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    competence = models.ForeignKey(Competence, null=True, on_delete=models.SET_NULL)
    version = models.PositiveIntegerField(null=True, blank=True)
    plan = models.JSONField(default=dict)
    statut = models.CharField(max_length=16, default="en_cours")
    erreur = models.TextField(blank=True)
    duree_ms = models.FloatField(default=0)


class Modification(models.Model):
    """Section 20.6 : fichiers lus et modifiés par un chantier."""
    tache = models.ForeignKey(Tache, on_delete=models.CASCADE, related_name="modifications")
    fichier = models.CharField(max_length=512)
    empreinte_avant = models.CharField(max_length=64, blank=True)
    empreinte_apres = models.CharField(max_length=64, blank=True)
    patch = models.TextField(blank=True)
    annulee = models.BooleanField(default=False)


class Lacune(models.Model):
    slug = models.CharField(max_length=128)
    type = models.CharField(max_length=16)
    occurrences = models.IntegerField(default=1)
    priorite = models.FloatField(default=0.0)
    statut = models.CharField(max_length=16, default="ouverte")


class Bloc(models.Model):
    """Section 22.4 : maillon de la chaîne de hachage."""
    hash = models.CharField(max_length=64, primary_key=True)
    version = models.ForeignKey(VersionModele, null=True, on_delete=models.SET_NULL)
    parent = models.CharField(max_length=64, null=True, blank=True)
    liens = models.JSONField(default=list)
    env_hash = models.CharField(max_length=64)
    cree = models.DateTimeField(auto_now_add=True)


class FileTravail(models.Model):
    agent = models.CharField(max_length=32)
    charge = models.JSONField(default=dict)
    statut = models.CharField(max_length=16, default="a_faire")
    essais = models.IntegerField(default=0)
    reprise_apres = models.DateTimeField(null=True, blank=True)


# --- Sciences (21.7) ---
class Reference(models.Model):
    slug = models.SlugField(unique=True)
    domaine = models.CharField(max_length=32)
    valeur_ou_formule = models.TextField()
    unite = models.CharField(max_length=32, blank=True)
    source = models.CharField(max_length=512)
    version = models.CharField(max_length=32, default="1")


class Oracle(models.Model):
    famille = models.CharField(max_length=128, unique=True)
    competence = models.ForeignKey(Competence, on_delete=models.CASCADE)
    chemin = models.CharField(max_length=512)
    version = models.CharField(max_length=32, default="1")


class Attente(models.Model):
    tache = models.ForeignKey(Tache, on_delete=models.CASCADE)
    fiche = models.JSONField()
    obtenu = models.JSONField(null=True, blank=True)
    ecart = models.FloatField(null=True, blank=True)
    verdict = models.CharField(max_length=16, default="inconnu")


class Ecart(models.Model):
    # CORRECTION : related_name ajouté pour éviter le conflit avec le champ 'ecart' de Attente
    attente = models.ForeignKey(Attente, on_delete=models.CASCADE, related_name="ecarts")
    hypothese = models.CharField(max_length=128)
    experience = models.CharField(max_length=128)
    cause = models.TextField(blank=True)
    correction = models.TextField(blank=True)


# --- Sacs et outils (23.7) ---
class Sac(models.Model):
    nom = models.CharField(max_length=255, unique=True)
    version = models.CharField(max_length=64, blank=True)
    env_hash = models.CharField(max_length=64, default="")
    source = models.CharField(max_length=64, default="python")
    statut = models.CharField(max_length=16, default="connu")


class Outil(models.Model):
    id = models.CharField(max_length=255, primary_key=True)
    sac = models.CharField(max_length=255)
    niveau = models.CharField(max_length=16, default="session")
    fiche = models.JSONField(default=dict)
    source = models.TextField(blank=True)
    empreinte = models.CharField(max_length=64, blank=True)
    usages = models.IntegerField(default=0)
    echecs = models.IntegerField(default=0)
    statut = models.CharField(max_length=16, default="actif")


# --- Architecture (24.5) ---
class Architecture(models.Model):
    requete = models.ForeignKey(Requete, on_delete=models.CASCADE)
    pieces = models.JSONField(default=list)
    verdict = models.CharField(max_length=16, default="en_attente")
    motif = models.TextField(blank=True)


# --- Socle (25.7) ---
class JeuSocle(models.Model):
    famille = models.CharField(max_length=64)
    empreinte = models.CharField(max_length=64)
    env_hash = models.CharField(max_length=64)
    nb_exemples = models.IntegerField(default=0)
    statut = models.CharField(max_length=16, default="en_construction")

    class Meta:
        unique_together = ("famille", "empreinte")
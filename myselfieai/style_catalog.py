"""Catalogue des styles MySelfieAI livrés avec chaque installation."""
from types import MappingProxyType


FIXED_STYLE_PROMPTS = MappingProxyType(
    {'Manga': '"Transforme cette photo en une illustration d\'animation japonaise des années '
              '2000, style peinture gouache et aquarelle, couleurs naturelles et réalistes, '
              "fort contraste avec des ombres profondes et marquées, traits d'encre dessinés à "
              'la main, lumière du jour authentique et atmosphère poétique. Garde la '
              'composition et les poses d\'origine."',
     'GTA 6': 'Transforme cette photo en une illustration dans le style graphique de GTA VI '
              '(Grand Theft Auto 6), avec une esthétique cinématographique inspirée de Vice '
              'City. Utilise des couleurs vibrantes et saturées, des contrastes prononcés, des '
              'ombres profondes, des contours nets et des textures semi-réalistes. Ajoute une '
              'ambiance tropicale luxueuse, une lumière chaude de coucher de soleil et des '
              'nuances roses, violettes et orangées. Reproduis fidèlement les visages, les '
              'expressions, les vêtements, les poses et la composition d’origine. Le résultat '
              'doit ressembler à une illustration promotionnelle officielle de GTA VI, en haute '
              'définition, sans texte, sans logo et sans interface de jeu.',
     'Voguebooth': 'Transforme cette photographie VogueBooth en une photographie événementielle '
                   'haut de gamme, digne d’un magazine de luxe.\n'
                   '\n'
                   'Nettoyage :\n'
                   '- Supprimer intégralement les traces de doigts, poussières, rayures, taches '
                   'et salissures présentes sur la vitre.\n'
                   '- Supprimer les reflets parasites et les défauts visuels du plexiglas.\n'
                   '- Nettoyer visuellement le sol, les rideaux et les parois de la cabine.\n'
                   '\n'
                   'Qualité photographique :\n'
                   '- Améliorer la netteté et la résolution.\n'
                   '- Corriger le flou, le bruit numérique et les défauts d’exposition.\n'
                   '- Créer un éclairage professionnel de studio, doux, lumineux et homogène.\n'
                   '- Améliorer le contraste et la profondeur des couleurs.\n'
                   '- Rendre les écritures sur la vitre parfaitement nettes, lisibles et '
                   'élégantes.\n'
                   '\n'
                   'Contraintes impératives :\n'
                   '- Conserver exactement les mêmes personnes, visages, expressions, '
                   'coiffures, morphologies, vêtements et accessoires.\n'
                   '- Conserver les positions et les postures originales.\n'
                   '- Respecter strictement les inscriptions existantes, sans modifier leur '
                   'texte, leur emplacement ou leur typographie.\n'
                   '- Conserver la perspective, le cadrage et les proportions de la '
                   'photographie.\n'
                   '- Ne pas inventer de nouveaux éléments.\n'
                   '- Ne pas appliquer de filtre artistique ni d’effet cartoon.\n'
                   '- Ne pas lisser excessivement la peau.\n'
                   '\n'
                   'Le résultat doit être totalement photoréaliste, naturel, élégant et '
                   'impeccable, comme si la photographie originale avait été réalisée avec une '
                   'vitre parfaitement propre et un éclairage professionnel de studio de luxe.\n'
                   '\n'
                   'Retourner uniquement la photographie finale.'}
)

DEFAULT_STYLE_GROUP = "Mes styles"

_FIXED_STYLE_NAMES = {
    "manga": "Manga",
    "gta": "GTA 6",
    "gta6": "GTA 6",
    "gtavi": "GTA 6",
    "vogueboot": "Voguebooth",
    "voguebooth": "Voguebooth",
}


def fixed_style_name(name):
    return _FIXED_STYLE_NAMES.get("".join(name.casefold().split()))

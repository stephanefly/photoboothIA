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
                   'Retourner uniquement la photographie finale.',
     'Bal royal — Bridgerton': """Transforme cette photo en portrait de bal royal, dans une ambiance romantique et luxueuse inspirée de Bridgerton.

Produis une photo en paysage horizontal, au ratio 3:2, pour un tirage 15 × 10 cm. Conserve le cadrage d’origine des personnes. Si la source est verticale, prolonge le décor sur les côtés sans étirer ni couper les personnes.

Conserve exactement les mêmes personnes, leurs visages, expressions, carnations, âges, coiffures et morphologies. Garde leur position et leur posture. Pour une photo de groupe, préserve la place de chacun et garde tous les visages dégagés. Conserve les lunettes d’origine.

Remplace les vêtements modernes par des tenues de bal du début du XIXᵉ siècle, adaptées à chaque personne. Robes taille empire en soie, broderies fines, perles et gants élégants, ou redingotes ajustées, gilets brodés et cravates en soie. Utilise des tons ivoire, bleu poudré, rose ancien et vert sauge, avec quelques touches dorées.

Installe la scène dans une grande salle de bal de château, avec des arches gothiques, des lustres à bougies, de grands bouquets et un sol en pierre claire. Crée une lumière chaude et douce sur les visages, avec un fond légèrement flou.

Rendu photographique réaliste, élégant et lumineux. Visages nets, peau naturelle et détails fins sur les tissus. N’ajoute ni personne, ni texte, ni logo. N’altère pas les mains ni les traits du visage."""}
)

DEFAULT_STYLE_GROUP = "Mes styles"

_FIXED_STYLE_NAMES = {
    "manga": "Manga",
    "gta": "GTA 6",
    "gta6": "GTA 6",
    "gtavi": "GTA 6",
    "vogueboot": "Voguebooth",
    "voguebooth": "Voguebooth",
    "balroyal—bridgerton": "Bal royal — Bridgerton",
}


def fixed_style_name(name):
    return _FIXED_STYLE_NAMES.get("".join(name.casefold().split()))

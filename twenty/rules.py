import re
import secrets

from twenty.settings import clean_text

MAX_QUESTIONS = 20
HINT_AFTER = 10
MAX_LINE = 200

SECRETS = [
    {"id": "elephant", "name": "elephant", "aliases": ["elephants"], "category": "animal",
     "facts": ["It is an animal", "it is very big", "it has trunk", "it has four legs", "it is grey",
               "it lives on land", "it eats plants", "it lives in Africa or Asia", "it has big ears"]},

    {"id": "penguin", "name": "penguin", "aliases": ["penguins"], "category": "animal",
     "facts": ["It is an animal", "it is a bird", "it cannot fly", "it can swim very well",
               "it is black and white", "it lives in cold places", "it eats fish",
               "it walks by waddling", "it lives mostly in the Southern Hemisphere"]},

    {"id": "pizza", "name": "pizza", "aliases": ["pizzas"], "category": "food",
     "facts": ["It is a food", "it is usually round", "it is baked in an oven", "it has a bread base",
               "it often has tomato sauce", "it usually has cheese on top", "it is cut into slices",
               "it comes from Italy", "it can have many different toppings"]},

    {"id": "banana", "name": "banana", "aliases": ["bananas"], "category": "food",
     "facts": ["It is a food", "it is a fruit", "it is yellow when ripe", "it is long and curved",
               "you peel it before eating", "it is sweet", "it grows in bunches",
               "it grows in warm countries", "monkeys are said to love it"]},

    {"id": "bicycle", "name": "bicycle", "aliases": ["bicycles", "bike", "bikes", "cycle"], "category": "object",
     "facts": ["It is an object", "it has two wheels", "you ride it", "you push pedals to move it",
               "it has handlebars", "it has a seat", "it does not need fuel",
               "it has a chain", "it is used for transport and exercise"]},

    {"id": "guitar", "name": "guitar", "aliases": ["guitars"], "category": "object",
     "facts": ["It is an object", "it is a musical instrument", "it has strings", "it usually has six strings",
               "you play it with your fingers or a pick", "it has a long neck", "it is often made of wood",
               "it can be acoustic or electric", "it is popular in rock and pop music"]},

    {"id": "umbrella", "name": "umbrella", "aliases": ["umbrellas", "brolly"], "category": "object",
     "facts": ["It is an object", "it protects you from rain", "it can also block the sun",
               "it opens and closes", "it has a handle", "you hold it above your head",
               "it is made of fabric and metal", "it can fold up small", "it has a curved canopy"]},

    {"id": "pyramid", "name": "pyramid", "aliases": ["pyramids", "the pyramids", "great pyramid"], "category": "place",
     "facts": ["It is a place", "it is very old", "it has a triangular shape", "it is made of stone blocks",
               "the most famous ones are in Egypt", "it was built as a tomb for kings",
               "it is in the desert", "it has a pointed top", "tourists visit it"]},

    {"id": "moon", "name": "moon", "aliases": ["the moon", "luna"], "category": "place",
     "facts": ["It is a place", "it is in space", "it goes around the Earth", "it shines at night",
               "it has craters", "it changes shape in the sky", "people have walked on it",
               "it has no air to breathe", "it affects ocean tides"]},

    {"id": "telescope", "name": "telescope", "aliases": ["telescopes"], "category": "object",
     "facts": ["It is an object", "it helps you see far away things", "it is used to look at stars",
               "it has lenses or mirrors", "it is shaped like a tube", "you look through one end",
               "it often stands on a tripod", "scientists use it to study space",
               "Galileo used one to study the planets"]},
]

BY_ID = {item["id"]: item for item in SECRETS}

class BadMove(Exception):
    pass

def pick_secret():
    return secrets.choice(SECRETS)["id"]

def clean_line(text: str):
    text = clean_text(text)
    if not 2 <= len(text) <= MAX_LINE:
        raise BadMove(f"Type between 2 and {MAX_LINE} characters.")
    return text

def normal(text: str):
    text = " ".join(re.findall(r"[a-z]+", text.lower()))
    return re.sub(r"^(a|an|the) ", "", text)

def is_correct(secret_id: str, guess: str):
    secret = BY_ID[secret_id]
    return normal(guess) in {normal(name) for name in [secret["name"], *secret["aliases"]]}

def mentions_secret(secret_id: str, text: str):
    secret = BY_ID[secret_id]
    lowered = text.lower()
    return any(re.search(rf"\b{re.escape(name.lower())}\b", lowered) for name in [secret["name"], *secret["aliases"]])

def fallback_hint(secret_id: str):
    return BY_ID[secret_id]["facts"][3].capitalize() + "."

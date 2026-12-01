# Copia este archivo como config.py y escribe tus valores.
# config.py NO se sube a GitHub (está en el .gitignore).
#
# En la consola de Alexa (skill «Alexa-hosted») config.py se crea a mano en el
# editor de código, junto a lambda_function.py. Ahí queda privado de la skill.

# Dirección pública del túnel de la Pi, sin diagonal al final.
# Con ngrok gratis es tu «dev domain», por ejemplo https://algo-raro.ngrok-free.dev
URL_API = "https://tu-dominio.ngrok-free.dev"

# La MISMA clave que API_CLAVE en servidor/.env de la Raspberry Pi.
API_CLAVE = "escribe_aqui_la_misma_clave_del_env_de_la_Pi"

# Segundos que espera la skill a que la Pi conteste. Alexa ya gasta 1 o 2 s,
# y el objetivo del charter es < 5 s de punta a punta.
TIEMPO_LIMITE_S = 3

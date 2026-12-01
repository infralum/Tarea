# discretizando-el-tiempo-continuo

Para poder levantar el proyecto usted debe ejecutar:

docker compose up -d --build

Luego verifique la url: localhost:8000

Si hay un error de conexion con la base de datos, cambiar 'db' por localhost o docker.internal.host o llame al profesor


docker compose up -d --build 
docker compose exec api python manage.py migrate
docker compose exec api python poblar_personajes.py
localhost:8000

import mysql.connector
from dotenv import load_dotenv
import os

load_dotenv()

def get_db_connection():
    connect_kwargs = {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT", 3306)),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "database": os.getenv("DB_NAME", "defaultdb"),
        "ssl_disabled": False,
    }
    ssl_ca = os.getenv("DB_SSL_CA")
    if ssl_ca:
        connect_kwargs["ssl_ca"] = ssl_ca
    connection = mysql.connector.connect(**connect_kwargs)
    return connection

import pymysql

def conectar():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="",
        database="portal_cultural_mogi",
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
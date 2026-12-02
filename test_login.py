from backend.models import User
from getpass import getpass

email = input("delosojannaleee@gmail.com ").strip().lower()
password = getpass("12345678910 ")

user = User.login(email, password)

if user:
    print("LOGIN MATCH: True")
    print("ROLE:", user["role"])
else:
    print("LOGIN MATCH: False")

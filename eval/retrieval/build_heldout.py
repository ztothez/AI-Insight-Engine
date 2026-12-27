import json
from pathlib import Path

OUTPUT = Path(__file__).parent / "heldout.jsonl"

QUERIES = {
    "h001": '''
def read_report(name):
    with open(name, 'r') as f:
        data = f.read()
    return process_data(data)
''',
    "h002": '''
data = pickle.loads(payload)
process_data(data)
''',
    "h003": '''
def login(username, password):
    if not is_valid_login(username, password):
        return False
    return True
''',
    "h004": '''
class UserManager:
    def save_to_database(self, user):
        self.db.insert(user)

    def send_welcome_email(self, user):
        self.mailer.send(user.email, "Welcome")

    def export_csv(self, users):
        return "\\n".join(u.email for u in users)
''',
    "h005": '''
def is_offer_active():
    return time.time() < 1609459200
''',
}

# "x" mode refuses to overwrite, so labels you add later are safe
with OUTPUT.open("x") as f:
    for query_id, code in QUERIES.items():
        row = {"id": query_id, "query": code.strip() + "\n", "relevant": []}
        f.write(json.dumps(row) + "\n")
def begruessung(name):
    return f"Hallo, {name}!"

class Zaehler:
    def __init__(self, start=0):
        self.wert = start

    def erhoehen(self, schritt=1):
        self.wert += schritt
        return self.wert

def gerade_zahlen(werte):
    return [wert for wert in werte if wert % 2 == 0]

if __name__ == "__main__":
    print(begruessung("Welt"))
    print(gerade_zahlen(range(10)))

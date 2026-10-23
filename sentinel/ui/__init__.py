"""Warstwa interfejsu (PyQt6).

Zalozenia projektowe - swiadomie odwrotne niz w wersji 1.x:

* bez emoji w etykietach, przyciskach i naglowkach (oryginal mial je
  w kazdym stringu: "Wlacz wszystko", "Windows Defender", "System"),
* zamiast ikon emoji - typografia (kolor, waga, rozstrzelenie liter) oraz
  geometryczne wskazniki stanu rysowane przez QPainter,
* geste upakowanie informacji: tabele i listy zamiast duzych kart z cieniami,
* stonowana, ciemna paleta bez gradientow,
* kazda opcja pokazuje swoj rzeczywisty stan systemu, a nie domysl,
* komunikaty mowia co sie stalo i dlaczego, a nie tylko "Gotowe".
"""

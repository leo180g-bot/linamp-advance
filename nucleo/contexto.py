"""Objeto que se entrega a cada módulo con lo que necesita para trabajar."""


class Contexto:
    def __init__(self, raiz, config, bus, motor, db):
        self.raiz = raiz
        self.config = config
        self.bus = bus
        self.motor = motor
        self.db = db

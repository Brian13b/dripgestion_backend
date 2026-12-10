from sqlalchemy import Numeric

# Importes: la base guarda y suma centavos exactos (BUG-19). En Python se leen como
# float (asdecimal=False) para que la API siga devolviendo números y no texto.
Dinero = Numeric(12, 2, asdecimal=False)
# Mayor importe que entra en la columna; las entradas se validan contra este tope.
DINERO_MAXIMO = 9_999_999_999.99

"""Motori di calcolo (livello "engines" del documento di architettura).

Funzioni pure: ricevono dati gia' filtrati "as of" e restituiscono risultati tracciabili.
Non leggono il database, non usano la rete e non chiamano Claude (ADR 0004, 0007).
"""

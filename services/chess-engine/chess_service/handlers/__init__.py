"""One function per endpoint: a validated contract request in, a contract response out.

Handlers translate between the wire contract (v0.2) and the rules layer. They hold
no chess logic of their own, with one deliberate exception: `contract_v02` decides
which internal relations the v0.2 contract calls a "pin" or an "x-ray".
"""

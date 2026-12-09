"藏影 · 博物馆借展撤展索引操作入口。"
from domain import loans, wire, generation, withdrawal, display

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'loans-near-expiry': (loans.agreements_near_expiry, TEAM),
    'bulletin-proof': (wire.proof_trail, TEAM),
    'quarantine-inbox': (wire.quarantine_inbox, TEAM),
    'generation-diff': (generation.changed_cards, TEAM),
    'recall-impact': (withdrawal.recall_impact, TEAM),
    'guide-by-wing': (display.guide_by_wing, ALL),
    'related-cards': (display.related, ALL),
    'verify-tour-sheet': (display.verify_sheet, ALL),
    'card-source': (display.direct_source, TEAM),
    'register-room': (loans.put_room, ADMIN),
    'register-loan': (loans.register, ADMIN),
    'close-gallery': (loans.register_room_outage, TEAM),
    'room-schedule': (loans.schedule, ALL),
    'loans-by-lender': (loans.catalogue, TEAM),
    'receive-bulletin': (wire.ingest, TEAM),
    'resolve-quarantine': (wire.pardon, ADMIN),
    'inspect-watermark': (wire.backlog, TEAM),
    'build-generation': (generation.build, TEAM),
    'publish-generation': (generation.activate, ADMIN),
    'generation-report': (generation.overview, TEAM),
    'withdraw-object': (withdrawal.recall, ADMIN),
    'restore-previous-display': (withdrawal.rollback, ADMIN),
    'check-display-rights': (withdrawal.visibility_report, TEAM),
    'revert-history': (withdrawal.rollback_history, TEAM),
    'withdrawal-history': (withdrawal.recall_history, TEAM),
    'search-exhibition': (display.search, ALL),
    'exhibition-card': (display.card, ALL),
    'room-guide': (display.guide, ALL),
    'display-coverage': (display.coverage, ALL),
}

NO_REPLAY = frozenset({
    'loans-near-expiry', 'bulletin-proof', 'quarantine-inbox', 'generation-diff',
    'recall-impact', 'guide-by-wing', 'card-source',
    'related-cards',
    'verify-tour-sheet',
    'room-schedule',
    'loans-by-lender',
    'inspect-watermark',
    'generation-report',
    'check-display-rights',
    'revert-history',
    'withdrawal-history',
    'search-exhibition',
    'exhibition-card',
    'room-guide',
    'display-coverage',
})

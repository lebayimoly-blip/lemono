from datetime import datetime

INSURANCE_WARNING_DAYS = 30


def parse_date(value):
    """Parse une date stockée en base (formats tolérés : YYYY-MM-DD ou avec heure)."""
    if not value:
        return None
    value = str(value).strip()
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y'):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def insurance_status(vehicle):
    """Retourne 'expired', 'expiring_soon', 'valid' ou 'unknown' pour l'assurance du véhicule."""
    expiry = parse_date(vehicle.insurance_expiry)
    if not expiry:
        return 'unknown'
    days_left = (expiry.date() - datetime.now().date()).days
    if days_left < 0:
        return 'expired'
    if days_left <= INSURANCE_WARNING_DAYS:
        return 'expiring_soon'
    return 'valid'


def is_stolen(vehicle):
    """Un véhicule est considéré volé s'il a un incident de type 'vol' non résolu."""
    incidents = getattr(vehicle, 'incidents', None) or []
    return any(
        i.type == 'vol' and (getattr(i, 'status', 'ouvert') or 'ouvert') != 'résolu'
        for i in incidents
    )


def vehicle_alerts(vehicle):
    """Construit la liste des alertes à afficher pour un véhicule (contrôle routier)."""
    alerts = []

    if is_stolen(vehicle):
        alerts.append({
            'level': 'danger',
            'icon': '🔴',
            'message': f"Véhicule signalé VOLÉ (plaque {vehicle.plate})",
        })

    status = insurance_status(vehicle)
    if status == 'expired':
        alerts.append({
            'level': 'danger',
            'icon': '⚠️',
            'message': f"Assurance EXPIRÉE depuis le {vehicle.insurance_expiry}",
        })
    elif status == 'expiring_soon':
        alerts.append({
            'level': 'warning',
            'icon': '⏳',
            'message': f"Assurance expire bientôt ({vehicle.insurance_expiry})",
        })
    elif status == 'unknown':
        alerts.append({
            'level': 'warning',
            'icon': '❔',
            'message': "Date d'expiration d'assurance non renseignée",
        })

    return alerts

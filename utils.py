def get_incidents(session):
    incidents = session.query(Incident).all()
    for incident in incidents:
        if incident.type == 'véhicule volé':
            incident.alerte = f"🔴 Véhicule volé le {incident.date}"
    return incidents

"""Helpers to make decisions based on the version of the connected Zabbix API."""

__all__ = ('get_api_version', 'supports_hostinterface_api', 'supports_snmp_retries')

# Zabbix 8.0 removed hostinterface.create/update/delete/massadd/massremove: interfaces are managed through host.create/host.update
HOSTINTERFACE_API_REMOVED_IN = 8.0
# Zabbix 8.0 added the 'retries' SNMP interface detail
SNMP_RETRIES_ADDED_IN = 8.0


def get_api_version(api) -> float:
    """Return the major version (e.g. 7.0, 7.4, 8.0) of a zabbix_utils ZabbixAPI instance; 0.0 when unknown."""
    version = getattr(api, 'version', None)
    if version is None:
        return 0.0
    try:
        return float(getattr(version, 'major', version))
    except (TypeError, ValueError):
        return 0.0


def supports_hostinterface_api(api) -> bool:
    version = get_api_version(api)
    return not version or version < HOSTINTERFACE_API_REMOVED_IN


def supports_snmp_retries(api) -> bool:
    return get_api_version(api) >= SNMP_RETRIES_ADDED_IN

"""Location/context tags (site, region, ...) attached to Zabbix hosts, so outages can be grouped and correlated per site."""

from nbxsync.settings import get_plugin_settings

__all__ = ('get_location_tags', 'resolve_location_value')


def resolve_location_value(obj, attr_path):
    """Resolve a dotted attribute path on obj; returns '' if any part is missing/None."""
    value = obj
    for attr in attr_path.split('.'):
        value = getattr(value, attr, None)
        if value is None:
            return ''
    return str(value)


def get_location_tags(obj, pluginsettings=None):
    pluginsettings = pluginsettings or get_plugin_settings()
    if not getattr(pluginsettings, 'attach_location_tags', False):
        return []

    tags = []
    for tag, attr_path in (getattr(pluginsettings, 'location_tags', None) or {}).items():
        value = resolve_location_value(obj, attr_path)
        if value:
            tags.append({'tag': tag, 'value': value})
    return tags

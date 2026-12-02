import logging

from django.contrib.contenttypes.models import ContentType

from nbxsync.models import ZabbixServer, ZabbixServerAssignment
from nbxsync.settings import get_plugin_settings

__all__ = ('FormDefaultsMixin',)
logger = logging.getLogger(__name__)


class FormDefaultsMixin:
    """
    Pre-fill a *new* object's form, so the same values don't have to be typed again and again.

    Order of precedence (first wins):
      1. Values already present in ``initial`` (URL parameters, NetBox "Clone", assigned object prefill)
      2. ``form_defaults[<model_name>]`` from the plugin configuration
      3. For a ``zabbixserver`` field: the Zabbix Server of the assigned object's only ZabbixServerAssignment,
         then the configured ``default_zabbixserver``, then the only ZabbixServer if exactly one exists
      4. For a ``ip`` field: the primary IP of the assigned Device / Virtual Machine

    Must be placed *before* ``NetBoxModelForm`` in the class bases, so it runs after the form's own
    ``__init__`` has built ``initial``.
    """

    def __init__(self, *args, **kwargs):
        instance = kwargs.get('instance')
        is_new = instance is None or instance.pk is None

        if is_new:
            initial = dict(kwargs.get('initial') or {})
            try:
                self._apply_form_defaults(initial)
            except Exception as e:  # Never break a form because of a default
                logger.debug('Unable to apply form defaults for %s: %s', self.__class__.__name__, e)
            kwargs['initial'] = initial

        super().__init__(*args, **kwargs)

    # Helpers
    def _model_name(self):
        return self._meta.model._meta.model_name

    def _declared(self, field_name):
        return field_name in self.base_fields

    def _assigned_object(self, initial):
        ct_id, obj_id = initial.get('assigned_object_type'), initial.get('assigned_object_id')
        if not ct_id or not obj_id:
            return None
        try:
            return ContentType.objects.get(pk=ct_id).get_object_for_this_type(pk=obj_id)
        except Exception:
            return None

    def _apply_form_defaults(self, initial):
        settings = get_plugin_settings()

        # 1. Configured defaults for this model
        for field_name, value in settings.form_defaults.get(self._model_name(), {}).items():
            if self._declared(field_name) and field_name not in initial:
                initial[field_name] = value

        assigned_object = self._assigned_object(initial)

        # 2. Zabbix Server
        if self._declared('zabbixserver') and not initial.get('zabbixserver'):
            server_id = self._default_zabbixserver_id(initial, assigned_object, settings)
            if server_id:
                initial['zabbixserver'] = server_id

        # 3. Primary IP of the assigned object
        if self._declared('ip') and not initial.get('ip') and assigned_object is not None:
            primary_ip = getattr(assigned_object, 'primary_ip', None)
            if primary_ip is not None:
                initial['ip'] = primary_ip.pk

    def _default_zabbixserver_id(self, initial, assigned_object, settings):
        if assigned_object is not None:
            server_ids = list(
                ZabbixServerAssignment.objects.filter(
                    assigned_object_type=initial['assigned_object_type'],
                    assigned_object_id=initial['assigned_object_id'],
                ).values_list('zabbixserver_id', flat=True)[:2]
            )
            if len(server_ids) == 1:
                return server_ids[0]

        if settings.default_zabbixserver:
            server = ZabbixServer.objects.filter(name=settings.default_zabbixserver).only('pk').first()
            if server:
                return server.pk

        server_ids = list(ZabbixServer.objects.values_list('pk', flat=True)[:2])
        if len(server_ids) == 1:
            return server_ids[0]

        return None

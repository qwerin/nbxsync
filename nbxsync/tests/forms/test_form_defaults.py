from unittest.mock import patch

from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from dcim.models import Device, DeviceRole, DeviceType, Interface, Manufacturer, Site
from ipam.models import IPAddress

from nbxsync.choices import ZabbixHostInterfaceTypeChoices
from nbxsync.forms import ZabbixHostInterfaceForm, ZabbixServerAssignmentForm
from nbxsync.models import ZabbixServer, ZabbixServerAssignment
from nbxsync.settings import PluginSettingsModel


class FormDefaultsMixinTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        site = Site.objects.create(name='Site', slug='site')
        manufacturer = Manufacturer.objects.create(name='Mfr', slug='mfr')
        devicetype = DeviceType.objects.create(manufacturer=manufacturer, model='Model', slug='model')
        role = DeviceRole.objects.create(name='Role', slug='role')
        cls.device = Device.objects.create(name='dev1', site=site, device_type=devicetype, role=role)
        iface = Interface.objects.create(device=cls.device, name='eth0', type='1000base-t')
        cls.ip = IPAddress.objects.create(address='192.0.2.10/24', assigned_object=iface)
        cls.device.primary_ip4 = cls.ip
        cls.device.save()
        cls.device_ct = ContentType.objects.get_for_model(Device)
        cls.server_a = ZabbixServer.objects.create(name='Zabbix A', url='http://a', token='a')

    def _initial(self):
        return {'assigned_object_type': self.device_ct.pk, 'assigned_object_id': self.device.pk}

    def test_single_server_is_preselected(self):
        form = ZabbixServerAssignmentForm(initial=self._initial())
        self.assertEqual(form.initial['zabbixserver'], self.server_a.pk)

    def test_multiple_servers_no_preselect(self):
        ZabbixServer.objects.create(name='Zabbix B', url='http://b', token='b')
        form = ZabbixServerAssignmentForm(initial=self._initial())
        self.assertNotIn('zabbixserver', form.initial)

    def test_server_from_single_assignment(self):
        server_b = ZabbixServer.objects.create(name='Zabbix B', url='http://b', token='b')
        ZabbixServerAssignment.objects.create(zabbixserver=server_b, assigned_object=self.device)
        form = ZabbixHostInterfaceForm(initial=self._initial())
        # Must be the server's PK, not the assignment's PK
        self.assertEqual(form.initial['zabbixserver'], server_b.pk)

    def test_configured_default_server(self):
        ZabbixServer.objects.create(name='Zabbix B', url='http://b', token='b')
        with patch('nbxsync.forms.mixins.get_plugin_settings', return_value=PluginSettingsModel(default_zabbixserver='Zabbix A')):
            form = ZabbixServerAssignmentForm(initial=self._initial())
        self.assertEqual(form.initial['zabbixserver'], self.server_a.pk)

    def test_form_defaults_from_settings(self):
        settings = PluginSettingsModel(form_defaults={'ZabbixHostInterface': {'type': ZabbixHostInterfaceTypeChoices.SNMP, 'snmp_version': 3, 'unknown_field': 'x'}})
        with patch('nbxsync.forms.mixins.get_plugin_settings', return_value=settings):
            form = ZabbixHostInterfaceForm(initial=self._initial())
        self.assertEqual(form.initial['type'], ZabbixHostInterfaceTypeChoices.SNMP)
        self.assertEqual(form.initial['snmp_version'], 3)
        self.assertNotIn('unknown_field', form.initial)

    def test_explicit_initial_wins(self):
        settings = PluginSettingsModel(form_defaults={'zabbixhostinterface': {'snmp_version': 3}})
        with patch('nbxsync.forms.mixins.get_plugin_settings', return_value=settings):
            form = ZabbixHostInterfaceForm(initial={**self._initial(), 'snmp_version': 1})
        self.assertEqual(form.initial['snmp_version'], 1)

    def test_primary_ip_prefilled(self):
        form = ZabbixHostInterfaceForm(initial=self._initial())
        self.assertEqual(form.initial['ip'], self.ip.pk)

    def test_existing_object_untouched(self):
        assignment = ZabbixServerAssignment.objects.create(zabbixserver=self.server_a, assigned_object=self.device)
        with patch('nbxsync.forms.mixins.get_plugin_settings', return_value=PluginSettingsModel(form_defaults={'zabbixserverassignment': {'sync_enabled': False}})):
            form = ZabbixServerAssignmentForm(instance=assignment)
        self.assertNotEqual(form.initial.get('sync_enabled'), False)

    def test_port_defaults_to_interface_type(self):
        data = {'zabbixserver': self.server_a.pk, 'type': ZabbixHostInterfaceTypeChoices.SNMP, 'useip': 1, 'interface_type': 1, 'device': self.device.pk, 'ip': self.ip.pk, 'snmp_version': 2, 'snmp_usebulk': True, 'snmp_max_repetitions': 10, 'tls_connect': 1, 'tls_accept': [1]}
        form = ZabbixHostInterfaceForm(data=data)
        form.is_valid()
        self.assertEqual(form.cleaned_data.get('port'), 161)

    def test_use_default_port_checkbox_overrides(self):
        data = {'zabbixserver': self.server_a.pk, 'type': ZabbixHostInterfaceTypeChoices.SNMP, 'port': 10050, 'use_defaultport': 'on', 'useip': 1, 'interface_type': 1, 'device': self.device.pk, 'ip': self.ip.pk, 'snmp_version': 2, 'snmp_usebulk': True, 'snmp_max_repetitions': 10, 'tls_connect': 1, 'tls_accept': [1]}
        form = ZabbixHostInterfaceForm(data=data)
        form.is_valid()
        self.assertEqual(form.cleaned_data.get('port'), 161)

    def test_custom_port_kept(self):
        data = {'zabbixserver': self.server_a.pk, 'type': ZabbixHostInterfaceTypeChoices.SNMP, 'port': 1161, 'useip': 1, 'interface_type': 1, 'device': self.device.pk, 'ip': self.ip.pk, 'snmp_version': 2, 'snmp_usebulk': True, 'snmp_max_repetitions': 10, 'tls_connect': 1, 'tls_accept': [1]}
        form = ZabbixHostInterfaceForm(data=data)
        form.is_valid()
        self.assertEqual(form.cleaned_data.get('port'), 1161)

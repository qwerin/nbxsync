from types import SimpleNamespace
from unittest.mock import MagicMock

from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from dcim.models import Device
from ipam.models import IPAddress
from utilities.testing import create_test_device

from nbxsync.choices import ZabbixHostInterfaceTypeChoices
from nbxsync.models import ZabbixHostInterface, ZabbixServer, ZabbixServerAssignment
from nbxsync.utils.sync import HostSync
from nbxsync.utils.zabbixversion import get_api_version, supports_hostinterface_api, supports_snmp_retries


def make_api(version):
    api = MagicMock()
    api.version = SimpleNamespace(major=version)
    return api


class ZabbixVersionHelperTestCase(TestCase):
    def test_versions(self):
        self.assertEqual(get_api_version(make_api(7.4)), 7.4)
        self.assertEqual(get_api_version(SimpleNamespace()), 0.0)
        self.assertTrue(supports_hostinterface_api(make_api(7.0)))
        self.assertFalse(supports_hostinterface_api(make_api(8.0)))
        self.assertFalse(supports_snmp_retries(make_api(7.4)))
        self.assertTrue(supports_snmp_retries(make_api(8.0)))


class HostSyncZabbix8TestCase(TestCase):
    def setUp(self):
        self.device = create_test_device(name='Zbx8 Device')
        ct = ContentType.objects.get_for_model(Device)
        self.server = ZabbixServer.objects.create(name='Zabbix 8', url='http://z8', token='t')
        self.assignment = ZabbixServerAssignment.objects.create(zabbixserver=self.server, assigned_object=self.device, hostid=500)
        ip = IPAddress.objects.create(address='198.51.100.5/24')
        self.agent = ZabbixHostInterface.objects.create(zabbixserver=self.server, assigned_object_type=ct, assigned_object_id=self.device.pk, type=ZabbixHostInterfaceTypeChoices.AGENT, interface_type=1, ip=ip, port=10050, interfaceid=11)
        self.snmp = ZabbixHostInterface.objects.create(zabbixserver=self.server, assigned_object_type=ct, assigned_object_id=self.device.pk, type=ZabbixHostInterfaceTypeChoices.SNMP, interface_type=1, ip=ip, port=161, snmp_version=2, snmp_retries=3)
        self.all_objects = {'hostinterfaces': [self.agent, self.snmp]}

    def test_returns_false_on_zabbix7(self):
        api = make_api(7.0)
        self.assertFalse(HostSync(api, self.assignment, all_objects=self.all_objects).sync_hostinterfaces())
        api.host.update.assert_not_called()

    def test_pushes_full_interface_set_and_maps_new_ids(self):
        api = make_api(8.0)
        existing = {'interfaceid': '11', 'type': '1', 'main': '1', 'useip': '1', 'ip': '198.51.100.5', 'dns': '', 'port': '10050'}
        created = {'interfaceid': '12', 'type': '2', 'main': '1', 'useip': '1', 'ip': '198.51.100.5', 'dns': '', 'port': '161'}
        api.hostinterface.get.side_effect = [[existing, {**existing, 'interfaceid': '99'}], [existing, created]]

        self.assertTrue(HostSync(api, self.assignment, all_objects=self.all_objects).sync_hostinterfaces())

        kwargs = api.host.update.call_args.kwargs
        self.assertEqual(kwargs['hostid'], '500')
        interfaces = kwargs['interfaces']
        self.assertEqual(len(interfaces), 2)  # interface 99 is dropped by omission
        agent, snmp = interfaces
        self.assertEqual(agent['interfaceid'], '11')
        self.assertNotIn('interfaceid', snmp)
        self.assertNotIn('hostid', snmp)
        self.assertEqual(snmp['details']['retries'], '3')
        api.hostinterface.create.assert_not_called()
        api.hostinterface.update.assert_not_called()

        self.snmp.refresh_from_db()
        self.assertEqual(self.snmp.interfaceid, 12)

    def test_stale_interfaceid_is_recreated(self):
        api = make_api(8.0)
        api.hostinterface.get.side_effect = [[], []]
        HostSync(api, self.assignment, all_objects=self.all_objects).sync_hostinterfaces()
        agent = api.host.update.call_args.kwargs['interfaces'][0]
        self.assertNotIn('interfaceid', agent)

    def test_main_is_enforced_per_type(self):
        api = make_api(8.0)
        self.agent.interface_type = 0
        api.hostinterface.get.side_effect = [[], []]
        HostSync(api, self.assignment, all_objects=self.all_objects).sync_hostinterfaces()
        interfaces = api.host.update.call_args.kwargs['interfaces']
        self.assertEqual({int(i['type']): int(i['main']) for i in interfaces}, {1: 1, 2: 1})

    def test_check_and_verify_are_noops_on_zabbix8(self):
        api = make_api(8.0)
        sync = HostSync(api, self.assignment, all_objects=self.all_objects)
        sync.check_default_hostinterface()
        sync.verify_hostinterfaces()
        api.hostinterface.get.assert_not_called()
        api.hostinterface.delete.assert_not_called()


class LocationTagsTestCase(TestCase):
    def test_location_tags(self):
        from dcim.models import Region

        from nbxsync.settings import PluginSettingsModel
        from nbxsync.utils.location_tags import get_location_tags

        device = create_test_device(name='Loc Device')
        region = Region.objects.create(name='Praha', slug='praha')
        device.site.region = region
        device.site.save()

        self.assertEqual(get_location_tags(device, PluginSettingsModel()), [])

        tags = get_location_tags(device, PluginSettingsModel(attach_location_tags=True))
        tags_by_name = {tag['tag']: tag['value'] for tag in tags}
        self.assertEqual(tags_by_name['nb_site'], device.site.name)
        self.assertEqual(tags_by_name['nb_region'], 'Praha')
        self.assertNotIn('nb_location', tags_by_name)  # no location set -> no empty tag

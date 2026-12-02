from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase

from nbxsync.settings import PluginSettingsModel
from nbxsync.utils.trigger_dependency_sync import (
    FALLBACK_LEVEL_INDEX,
    get_child_devices,
    get_effective_level,
    get_parent_devices,
)

MODULE = 'nbxsync.utils.trigger_dependency_sync'


def dev(pk, role):
    return SimpleNamespace(pk=pk, site_id=1, role=SimpleNamespace(name=role, slug=role.lower().replace(' ', '-')) if role else None)


class SiteFallbackTestCase(TestCase):
    def setUp(self):
        self.config = PluginSettingsModel(trigger_dependencies={'enabled': True, 'site_fallback': True, 'site_fallback_trigger_description': 'Unavailable by ICMP ping'}).trigger_dependencies
        self.disabled = PluginSettingsModel().trigger_dependencies
        self.gw1 = dev(1, 'Gateway')
        self.gw2 = dev(2, 'Firewall')
        self.switch = dev(3, 'Switch')
        self.ap = dev(4, 'Access Point')
        self.server = dev(5, 'Server')

    def test_effective_level_for_unclassified_device(self):
        index, level = get_effective_level(self.server, trigger_config=self.config)
        self.assertEqual(index, FALLBACK_LEVEL_INDEX)
        self.assertEqual(level.trigger_description, 'Unavailable by ICMP ping')
        self.assertEqual(get_effective_level(self.server, trigger_config=self.disabled), (None, None))

    @patch(f'{MODULE}.get_site_devices')
    @patch(f'{MODULE}.get_connected_devices', return_value=[])
    def test_uncabled_device_depends_on_site_gateways(self, _connected, site_devices):
        site_devices.return_value = [self.gw1, self.gw2, self.switch, self.ap]
        self.assertEqual(get_parent_devices(self.server, trigger_config=self.config), [self.gw1, self.gw2])
        site_devices.return_value = [self.gw1, self.gw2, self.switch, self.server]
        self.assertEqual(get_parent_devices(self.ap, trigger_config=self.config), [self.gw1, self.gw2])

    @patch(f'{MODULE}.get_site_devices')
    @patch(f'{MODULE}.get_connected_devices')
    def test_cable_path_wins_over_fallback(self, connected, site_devices):
        connected.return_value = [self.switch]
        site_devices.return_value = [self.gw1, self.switch]
        self.assertEqual(get_parent_devices(self.ap, trigger_config=self.config), [self.switch])
        site_devices.assert_not_called()

    @patch(f'{MODULE}.get_site_devices')
    @patch(f'{MODULE}.get_connected_devices', return_value=[])
    def test_no_fallback_when_disabled(self, _connected, site_devices):
        site_devices.return_value = [self.gw1]
        self.assertEqual(get_parent_devices(self.ap, trigger_config=self.disabled), [])
        self.assertEqual(get_parent_devices(self.server, trigger_config=self.disabled), [])

    @patch(f'{MODULE}.get_site_devices')
    @patch(f'{MODULE}.get_connected_devices', return_value=[])
    def test_top_level_device_has_no_fallback_parent(self, _connected, site_devices):
        site_devices.return_value = [self.gw2, self.switch]
        self.assertEqual(get_parent_devices(self.gw1, trigger_config=self.config), [])

    @patch(f'{MODULE}.get_site_devices')
    @patch(f'{MODULE}.get_connected_devices')
    def test_gateway_children_include_site_devices(self, connected, site_devices):
        connected.return_value = [self.switch]
        site_devices.return_value = [self.gw2, self.switch, self.ap, self.server]
        self.assertEqual(get_child_devices(self.gw1, trigger_config=self.config), [self.switch, self.ap, self.server])

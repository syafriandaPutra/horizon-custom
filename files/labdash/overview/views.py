"""Halaman Ringkasan Lab: satu layar untuk cek kondisi lab OpenStack.

Setiap pemanggilan API dibungkus try/except, jadi bila satu layanan mati
(mis. cinder), halaman tetap tampil dan bagian itu menampilkan pesan error.
"""
import logging

from django.utils.translation import gettext_lazy as _

from horizon import views

from openstack_dashboard import api
from openstack_dashboard.usage import quotas

LOG = logging.getLogger(__name__)

QUOTA_ITEMS = (
    ('instances', _("Instance"), ''),
    ('cores', _("vCPU"), ''),
    ('ram', _("RAM"), 'MB'),
    ('volumes', _("Volume"), ''),
    ('gigabytes', _("Kapasitas volume"), 'GB'),
    ('floatingip', _("Floating IP"), ''),
    ('network', _("Network"), ''),
    ('security_group', _("Security group"), ''),
)


def _up(state):
    return str(state).lower() in ('up', 'true', 'enabled', ':-)')


class IndexView(views.HorizonTemplateView):
    template_name = 'lab/overview/index.html'
    page_title = _("Ringkasan Lab")

    def _try(self, errors, label, func, default):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001 - tampilkan, jangan crash
            LOG.warning("Ringkasan Lab: gagal ambil %s: %s", label, exc)
            errors.append("%s: %s" % (label, exc))
            return default

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        req = self.request
        errors = []

        # ---------- Proyek aktif ----------
        servers = self._try(errors, "instance",
                            lambda: api.nova.server_list(req)[0], [])
        volumes = self._try(errors, "volume",
                            lambda: api.cinder.volume_list(req), [])
        networks = self._try(
            errors, "network",
            lambda: api.neutron.network_list_for_tenant(
                req, req.user.project_id), [])
        images = self._try(
            errors, "image",
            lambda: api.glance.image_list_detailed(req)[0], [])
        usages = self._try(
            errors, "quota",
            lambda: quotas.tenant_quota_usages(
                req, targets=tuple(k for k, _l, _u in QUOTA_ITEMS)), None)

        quota_rows = []
        if usages is not None:
            for key, label, unit in QUOTA_ITEMS:
                if key not in usages:
                    continue
                u = usages[key]
                quota, used = u.get('quota'), u.get('used', 0) or 0
                unlimited = quota in (None, -1, float('inf'))
                pct = 0 if unlimited or not quota else min(
                    100, int(round(100.0 * used / quota)))
                quota_rows.append({
                    'label': label, 'unit': unit, 'used': used,
                    'quota': '∞' if unlimited else quota, 'pct': pct,
                    'level': 'danger' if pct >= 90 else
                             'warning' if pct >= 70 else 'success',
                })

        instance_rows = []
        for s in servers:
            ips = []
            for net, addrs in (getattr(s, 'addresses', None) or {}).items():
                for a in addrs:
                    ips.append("%s (%s)" % (a.get('addr'),
                                            a.get('OS-EXT-IPS:type', net)))
            instance_rows.append({
                'name': s.name, 'status': s.status, 'ips': ", ".join(ips),
                'host': getattr(s, 'OS-EXT-SRV-ATTR:host', '') or '',
                'ok': s.status == 'ACTIVE',
            })

        ctx.update({
            'project_name': req.user.project_name,
            'user_name': req.user.username,
            'region': req.user.services_region,
            'cards': [
                {'label': _("Instance"), 'value': len(servers),
                 'sub': _("%s aktif") % sum(1 for r in instance_rows if r['ok'])},
                {'label': _("Volume"), 'value': len(volumes),
                 'sub': _("%s GB") % sum(getattr(v, 'size', 0) or 0
                                         for v in volumes)},
                {'label': _("Network"), 'value': len(networks), 'sub': ''},
                {'label': _("Image"), 'value': len(images), 'sub': ''},
            ],
            'quota_rows': quota_rows,
            'instance_rows': instance_rows,
            'is_admin': req.user.is_superuser,
        })

        # ---------- Endpoint (dari service catalog token) ----------
        endpoints = []
        for svc in req.user.service_catalog or []:
            for ep in svc.get('endpoints', []):
                if ep.get('interface') == 'public':
                    endpoints.append({'name': svc.get('name'),
                                      'type': svc.get('type'),
                                      'url': ep.get('url')})
        ctx['endpoints'] = sorted(endpoints, key=lambda e: e['type'] or '')

        # ---------- Kesehatan layanan (hanya admin) ----------
        if req.user.is_superuser:
            services = []
            for s in self._try(errors, "nova service",
                               lambda: api.nova.service_list(req), []):
                services.append({'svc': s.binary, 'host': s.host,
                                 'zone': getattr(s, 'zone', ''),
                                 'up': _up(s.state) and s.status == 'enabled',
                                 'state': "%s / %s" % (s.status, s.state)})
            for s in self._try(errors, "cinder service",
                               lambda: api.cinder.service_list(req), []):
                services.append({'svc': s.binary, 'host': s.host,
                                 'zone': getattr(s, 'zone', ''),
                                 'up': _up(s.state) and s.status == 'enabled',
                                 'state': "%s / %s" % (s.status, s.state)})
            for a in self._try(errors, "neutron agent",
                               lambda: api.neutron.agent_list(req), []):
                alive = getattr(a, 'alive', False)
                services.append({'svc': a.agent_type, 'host': a.host,
                                 'zone': getattr(a, 'availability_zone', '')
                                 or '',
                                 'up': bool(alive) and a.admin_state_up,
                                 'state': 'alive' if alive else 'DOWN'})
            services.sort(key=lambda r: (r['up'], r['svc'], r['host']))

            hypervisors = []
            for h in self._try(errors, "hypervisor",
                               lambda: api.nova.hypervisor_list(req), []):
                hypervisors.append({
                    'name': h.hypervisor_hostname,
                    'state': getattr(h, 'state', ''),
                    'up': getattr(h, 'state', 'up') == 'up',
                    'vms': getattr(h, 'running_vms', '-'),
                    'vcpus': "%s / %s" % (getattr(h, 'vcpus_used', '-'),
                                          getattr(h, 'vcpus', '-')),
                    'ram': "%s / %s" % (getattr(h, 'memory_mb_used', '-'),
                                        getattr(h, 'memory_mb', '-')),
                })
            ctx.update({
                'services': services,
                'services_down': sum(1 for r in services if not r['up']),
                'hypervisors': hypervisors,
            })

        ctx['errors'] = errors
        return ctx

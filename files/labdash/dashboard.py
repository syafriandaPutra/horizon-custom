from django.utils.translation import gettext_lazy as _

import horizon


class LabDashboard(horizon.Dashboard):
    name = _("Lab")
    slug = "lab"
    panels = ()            # panel ditambahkan lewat file enabled/_99991_lab_overview.py
    default_panel = "overview"


horizon.register(LabDashboard)

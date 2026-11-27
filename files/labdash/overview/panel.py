from django.utils.translation import gettext_lazy as _

import horizon


class Overview(horizon.Panel):
    name = _("Ringkasan Lab")
    slug = "overview"

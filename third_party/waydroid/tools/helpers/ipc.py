# Copyright 2022 Alessandro Astone
# SPDX-License-Identifier: GPL-3.0-or-later

# Our modifications for MultiPak (marked "MultiPak") are Copyright © 2026
# Goulielmos (for the MultiPak Project) and distributed under GPL-3.0-only.
# MultiPak: the selected named instance.
from multipak_instance import current as instance

# Currently implemented as FIFO
import os
import dbus

def DBusContainerService(object_path="/ContainerManager", intf="id.waydro.ContainerManager"):
    # MultiPak: the instance's own bus name.
    return dbus.Interface(dbus.SystemBus().get_object(instance().container_bus, object_path), intf)

def DBusSessionService(object_path="/SessionManager", intf="id.waydro.SessionManager"):
    # MultiPak: the instance's own bus name.
    return dbus.Interface(dbus.SessionBus().get_object(instance().session_bus, object_path), intf)

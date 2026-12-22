from flamapy.core.manifest import OperationCapability, PluginManifest
from flamapy.core.models.language_level import LanguageLevel, MajorLevel, MinorLevel

# Costs are estimated milliseconds from the 2026-12-20 calibration: 1,597 models (the SoSyM
# benchmark corpus plus betty synthetic models, 3-18,616 features) on Linux, 300 s cap per step.
# Each value is the 90th percentile of its size bin, counting a failure as the cap, and never
# decreases with the size; the failure curves give the share of the bin that did not finish.
# Compilation is the wall: 37% of the models of 201-500 features do not compile, 65% of those of
# 501-1,000 and all the ones measured beyond.
MANIFEST = PluginManifest(
    name='sdd',
    calibration='2026-12-20',
    extension='sdd',
    supported_level=LanguageLevel(MajorLevel.BOOLEAN, {MinorLevel.GROUP_CARDINALITY}),
    max_features=2000,
    transformation_cost_curve=((25, 2), (50, 4), (100, 9), (200, 91), (2000, 300000)),
    transformation_failure_curve=((200, 0.0), (500, 0.37), (1000, 0.65), (2000, 1.0)),
    operations={
        'satisfiable': OperationCapability(
            cost_curve=((100, 1), (200, 2), (500, 7), (1000, 59))),
        'configurations_number': OperationCapability(
            cost_curve=((25, 1), (50, 2), (100, 5), (200, 66), (1000, 7700))),
        # Core and dead features condition the SDD once per variable.
        'core_features': OperationCapability(
            cost_curve=((25, 1), (50, 2), (100, 5), (200, 210), (1000, 300000)),
            failure_curve=((200, 0.0), (1000, 0.1))),
        'dead_features': OperationCapability(
            cost_curve=((25, 1), (50, 2), (100, 5), (200, 160), (1000, 300000)),
            failure_curve=((200, 0.0), (1000, 0.16))),
    },
)

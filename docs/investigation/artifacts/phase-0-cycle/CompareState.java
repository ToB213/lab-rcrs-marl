import rescuecore2.log.ZipLogReader;
import rescuecore2.registry.Registry;
import rescuecore2.standard.entities.*;
import rescuecore2.worldmodel.EntityID;

class ReadState {
    public static void main(String[] args) throws Exception {
        Registry registry = Registry.SYSTEM_REGISTRY;
        registry.registerFactory(StandardEntityFactory.INSTANCE);
        registry.registerFactory(StandardPropertyFactory.INSTANCE);
        for (String path : args) {
            var log = new ZipLogReader(path, registry);
            for (int time = 1; time <= log.getMaxTimestep(); time++) {
                var world = log.getWorldModel(time);
                var road = (Road) world.getEntity(new EntityID(912));
                var police = (PoliceForce) world.getEntity(new EntityID(1962675462));
                System.out.printf("%s t=%d road912=%s policePosition=%s%n", path, time,
                    road.isBlockadesDefined() ? road.getBlockades() : "unknown",
                    police.isPositionDefined() ? police.getPosition() : "unknown");
            }
        }
    }
}

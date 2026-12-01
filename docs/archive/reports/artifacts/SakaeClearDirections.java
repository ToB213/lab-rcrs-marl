import clear.Geometry;
import java.awt.geom.Area;
import java.nio.file.Path;
import java.util.List;
import java.util.Locale;
import rescuecore2.log.ZipLogReader;
import rescuecore2.registry.Registry;
import rescuecore2.standard.entities.*;
import rescuecore2.worldmodel.EntityID;

class SakaeClearDirections {
    private static final int LENGTH = 10_000;
    private static final int RADIUS = 2_000;

    private static void measure(PoliceForce agent, String direction, int x, int y,
                                List<Blockade> blockades) {
        var clear = Geometry.getClearArea(agent, x, y, LENGTH, RADIUS);
        for (var blockade : blockades) {
            var patch = new Area(blockade.getShape());
            patch.intersect(clear);
            System.out.printf(Locale.ROOT, "%s,%s,%d,%d,%d,%d,%s,%d,%.9f%n",
                agent.getID(), direction, agent.getX(), agent.getY(), x, y,
                blockade.getID(), blockade.getRepairCost(), Geometry.surface(patch) / 1e6);
        }
    }

    public static void main(String[] args) throws Exception {
        var registry = Registry.SYSTEM_REGISTRY;
        registry.registerFactory(StandardEntityFactory.INSTANCE);
        registry.registerFactory(StandardPropertyFactory.INSTANCE);
        var archive = Path.of(args[0]).resolve("rescue.log.7z");
        var reader = new ZipLogReader(archive.toString(), registry);
        var world = StandardWorldModel.createStandardWorldModel(reader.getWorldModel(123));
        var road = (Road) world.getEntity(new EntityID(187127));
        var blockades = road.getBlockades().stream().map(world::getEntity)
            .map(Blockade.class::cast).toList();
        System.out.println("agent,direction,x,y,target_x,target_y,blockade,repair_cost,overlap_m2");
        // Actual destinations from the accepted commands at timestep 123.
        for (int[] logged : new int[][]{{571485875, 683104, 750789}, {609445223, 685770, 816592}}) {
            var agent = (PoliceForce) world.getEntity(new EntityID(logged[0]));
            if (!world.getObjectsInRange(agent.getX(), agent.getY(), LENGTH).contains(road)) {
                throw new IllegalStateException("Road is absent from the simulator's candidate areas");
            }
            measure(agent, "logged", logged[1], logged[2], blockades);
            for (int i = 0; i < 1440; i++) {
                double degrees = i / 4.0;
                double angle = Math.toRadians(degrees);
                int x = agent.getX() + (int) Math.round(2 * LENGTH * Math.cos(angle));
                int y = agent.getY() + (int) Math.round(2 * LENGTH * Math.sin(angle));
                measure(agent, Double.toString(degrees), x, y, blockades);
            }
        }
    }
}

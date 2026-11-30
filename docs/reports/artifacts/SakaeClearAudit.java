import clear.Geometry;
import java.awt.geom.Area;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Locale;
import java.util.regex.Pattern;
import rescuecore2.log.ZipLogReader;
import rescuecore2.registry.Registry;
import rescuecore2.standard.entities.*;
import rescuecore2.worldmodel.EntityID;

class SakaeClearAudit {
    static final EntityID ROAD = new EntityID(187127);


    private static String roadState(rescuecore2.worldmodel.WorldModel<?> world) {
        var road = (Road) world.getEntity(ROAD);
        return road.getBlockades().stream().map(id -> (Blockade) world.getEntity(id))
            .sorted(java.util.Comparator.comparingInt(b -> b.getID().getValue()))
            .map(b -> b.getID() + ":" + b.getRepairCost() + ":" + Arrays.toString(b.getApexes()))
            .toList().toString();
    }

    public static void main(String[] args) throws Exception {
        var registry = Registry.SYSTEM_REGISTRY;
        registry.registerFactory(StandardEntityFactory.INSTANCE);
        registry.registerFactory(StandardPropertyFactory.INSTANCE);
        var run = Path.of(args[0]);
        var log = new ZipLogReader(run.resolve("rescue.log.7z").toString(), registry);
        var comparison = new ZipLogReader(Path.of(args[1]).resolve("rescue.log.7z").toString(), registry);
        for (int tick = 34; tick <= 123; tick++) {
            if (!roadState(log.getWorldModel(tick)).equals(roadState(comparison.getWorldModel(tick)))) {
                System.out.println("DIFFERENT_ROAD " + tick);
            }
        }
        var end = log.getWorldModel(123);
        var road = (Road) end.getEntity(ROAD);
        var remaining = new Area();
        for (var id : road.getBlockades()) {
            var b = (Blockade) end.getEntity(id);
            remaining.add(new Area(b.getShape()));
            System.out.printf("FINAL %s %d %s%n", id, b.getRepairCost(), Arrays.toString(b.getApexes()));
        }
        var command = Pattern.compile("^RCRS_POLICE_COMMAND (\\d+) (\\d+) AKClearArea .*DestinationX = (-?\\d+), DestinationY = (-?\\d+)$");
        System.out.println("tick,agent,x,y,target_x,target_y,road_overlap_m2,final_overlap_m2,all_overlap_m2");
        try (var lines = Files.lines(run.resolve("kernel.out"))) {
            for (var line : (Iterable<String>) lines::iterator) {
                if (!line.startsWith("RCRS_POLICE_COMMAND ")) continue;
                var m = command.matcher(line);
                if (!m.matches()) continue;
                int tick = Integer.parseInt(m.group(1));
                if (tick < 35) continue;
                var world = log.getWorldModel(tick - 1);
                var agent = (PoliceForce) world.getEntity(new EntityID(Integer.parseInt(m.group(2))));
                int tx = Integer.parseInt(m.group(3)), ty = Integer.parseInt(m.group(4));
                var shape = Geometry.getClearArea(agent, tx, ty, 10000, 2000);
                var overlapRoad = new Area();
                var overlapOther = new Area();
                for (var e : world.getAllEntities()) {
                    if (!(e instanceof Blockade b)) continue;
                    var overlap = new Area(b.getShape());
                    overlap.intersect(shape);
                    (ROAD.equals(b.getPosition()) ? overlapRoad : overlapOther).add(overlap);
                }
                var overlapFinal = new Area(remaining);
                overlapFinal.intersect(shape);
                overlapOther.add(overlapRoad);
                System.out.printf(Locale.ROOT, "%d,%s,%d,%d,%d,%d,%.9f,%.9f,%.9f%n",
                    tick, agent.getID(), agent.getX(), agent.getY(), tx, ty,
                    Geometry.surface(overlapRoad)/1e6, Geometry.surface(overlapFinal)/1e6,
                    Geometry.surface(overlapOther)/1e6);
            }
        }
    }
}

package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.service.FilterExecutor;
import sciens.cyrodracs.appconfig.service.ViewDataService;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** Bug-fix plan B5: plain-text LIKE filters, related columns sorted by their text. */
@SpringBootTest
class ListFilterAndSortTest {

    @Autowired ViewDataService viewData;
    @Autowired FilterExecutor filterExecutor;

    @Test
    void percentAndUnderscoreArePlainText() {
        assertEquals("%50\\%%", FilterExecutor.containsPattern("50%"));
        assertEquals("%a\\_b%", FilterExecutor.containsPattern("a_b"));
        // No camera name contains a literal %: the filter finds nothing (before: every row)
        assertEquals(0, viewData.getDataPaged("e2eFieldsList", 0, 5,
                like("name", FilterExecutor.containsPattern("%")), null).totalCount());
        assertTrue(viewData.getDataPaged("e2eFieldsList", 0, 5,
                like("name", FilterExecutor.containsPattern("a")), null).totalCount() > 0);
    }

    @Test
    void aRelatedColumnSortsByTheTextItShows() {
        for (SortDirection direction : SortDirection.values()) {
            SortField sort = new SortField();
            sort.setField("producer");
            sort.setDirection(direction);
            List<String> shown = new ArrayList<>();
            for (Map<String, Object> row : viewData.getDataPaged("e2eFieldsList", 0, 40, null, List.of(sort)).items()) {
                shown.add(String.valueOf(row.get("producer")));
            }
            List<String> sorted = new ArrayList<>(shown);
            Comparator<String> byText = String.CASE_INSENSITIVE_ORDER;
            sorted.sort(direction == SortDirection.ASC ? byText : byText.reversed());
            assertEquals(sorted, shown, direction.name());
        }
    }

    @Test
    void sortFieldsAreExpandedOnlyForColumnsWithRendererSortFields() {
        EntityRenderer renderer = new EntityRenderer();
        SortField byName = new SortField();
        byName.setField("name");
        byName.setDirection(SortDirection.ASC);
        renderer.setSortFields(List.of(byName));
        TableColumn producer = new TableColumn();
        producer.setKey("producer");
        producer.setEntityRendererRef("r");
        TableColumn name = new TableColumn();
        name.setKey("name");

        SortField user = new SortField();
        user.setField("producer");
        user.setDirection(SortDirection.DESC);
        SortField plain = new SortField();
        plain.setField("name");
        plain.setDirection(SortDirection.ASC);

        List<SortField> result = filterExecutor.sortByShownText(List.of(user, plain),
                List.of(producer, name), Map.of("r", renderer));
        assertEquals("producer.name", result.get(0).getField());
        assertEquals(SortDirection.DESC, result.get(0).getDirection());
        assertSame(plain, result.get(1));
    }

    private static FilterNode like(String field, String pattern) {
        FilterNode n = new FilterNode();
        n.setType(FilterNodeType.COMPARISON);
        n.setField(field);
        n.setOperator(FilterOperator.LIKE);
        n.setValue(pattern);
        return n;
    }
}

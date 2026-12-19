package sciens.cyrodracs.appconfig;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import sciens.cyrodracs.appconfig.service.FilterExecutor;
import sciens.cyrodracs.appconfig.service.ViewDataService;
import photracs.model.CameraLensMount2CameraProducerRepository;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/** Bug-fix plan B4 step 4: list views ignore expression filters, consistently. */
@SpringBootTest
class ListViewExpressionFilterTest {

    @Autowired ViewDataService viewData;
    @Autowired CameraLensMount2CameraProducerRepository mappings;

    @Test
    void aListViewOnAnExpressionProviderShowsAllRowsOfTheFixedFilter() {
        // e2eExpressionProvider uses the test provider e2eMappingsByExpression (filter expression only)
        ViewDataService.PagedResult result = viewData.getDataPaged("e2eExpressionProvider", 0, 5);
        assertEquals(mappings.count(), result.totalCount());
    }

    @Test
    void expressionConditionsAreLeftOutNotComparedWithNull() {
        FilterNode fixed = comparison("name", "Nikon", null);
        FilterNode fromExpression = comparison("producer.name", null, "currentProducerName");
        FilterNode group = group(FilterNodeType.AND_GROUP, fixed, fromExpression);

        EntityProvider provider = new EntityProvider();
        provider.setFilter(group);
        FilterNode result = FilterExecutor.listViewFilter(provider);

        assertEquals(FilterNodeType.AND_GROUP, result.getType());
        assertEquals(List.of(fixed), result.getChildren());

        provider.setFilter(group(FilterNodeType.OR_GROUP, fromExpression));
        assertNull(FilterExecutor.listViewFilter(provider), "a group left empty disappears");

        provider.setFilter(fixed);
        assertSame(fixed, FilterExecutor.listViewFilter(provider));
    }

    private static FilterNode comparison(String field, String value, String expressionRef) {
        FilterNode n = new FilterNode();
        n.setType(FilterNodeType.COMPARISON);
        n.setField(field);
        n.setOperator(FilterOperator.EQUALS);
        n.setValue(value);
        n.setExpressionRef(expressionRef);
        return n;
    }

    private static FilterNode group(FilterNodeType type, FilterNode... children) {
        FilterNode n = new FilterNode();
        n.setType(type);
        n.setChildren(List.of(children));
        return n;
    }
}

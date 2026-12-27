using Gatehouse.Core.Schemas;

namespace Gatehouse.Tests;

public class SchemaTests
{
    [Theory]
    [InlineData("type user type doc { relation owner: person }", "unknown type 'person'")]
    [InlineData("type user type doc { relation owner: user#member }", "has no 'member'")]
    [InlineData("type user type doc { permission view = owner }", "has no 'owner'")]
    [InlineData("type user type doc { relation a: user permission v = a->view }", "type 'user' has no 'view'")]
    [InlineData("type user type doc { permission a = b permission b = a permission c = a->b }", "must start from a relation")]
    [InlineData("type user type g { relation m: user | g#m } type doc { relation o: g#m permission v = o->m }", "cannot pass through the set")]
    [InlineData("type user type doc { relation a: user relation a: user }", "defined twice")]
    [InlineData("type user type user", "defined twice")]
    [InlineData("type user type doc { relation a: user relation b: user relation c: user permission v = a + b - c }", "use brackets")]
    [InlineData("type user type doc { relation Owner: user }", "not a valid name")]
    [InlineData("type user type doc { relation a user }", "expected :")]
    [InlineData("type user type doc { relation a: user", "found 'end of file'")]
    [InlineData("type user $", "unexpected character '$'")]
    [InlineData("  // only a comment", "empty")]
    public void Compile_RefusesMistakes(string text, string expected)
    {
        var error = Assert.Throws<SchemaException>(() => Schema.Compile(text));
        Assert.Contains(expected, error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Compile_ReportsLineNumbersAndEveryProblem()
    {
        var error = Assert.Throws<SchemaException>(() => Schema.Compile("type user\ntype doc {\n  permission a = x\n  permission b = y\n}"));
        Assert.Equal([3, 4], error.Problems.Select(p => p.Line));
    }

    [Theory]
    [InlineData("type user type doc { relation r: user permission v = r - v }")]
    [InlineData("type user type doc { relation r: user permission a = r - b permission b = r - a }")]
    [InlineData("type user type doc { relation r: user relation parent: doc permission v = r - parent->v }")]
    public void Compile_RefusesARuleThatDependsOnItsOwnDenial(string text)
    {
        var error = Assert.Throws<SchemaException>(() => Schema.Compile(text));
        Assert.Contains("no answer", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Compile_AllowsRecursionThroughTheKeptSide()
    {
        var schema = Schema.Compile("type user type doc { relation r: user relation parent: doc relation b: user permission v = (r + parent->v) - b }");
        Assert.NotNull(schema.Find("doc", "v"));
    }

    [Theory]
    [InlineData("student:s1#teaches@user:a", "no relation 'teaches'")]
    [InlineData("student:s1#view_profile@user:a", "is a permission")]
    [InlineData("student:s1#tutor@group:g#member", "accepts user, not group#member")]
    [InlineData("student:s1#tutor@college:n", "accepts user, not college")]
    public void Reject_ExplainsWhyAFactDoesNotFit(string fact, string expected)
    {
        var problem = Schema.Compile(TestStore.CollegeRules).Reject(Relationship.Parse(fact));
        Assert.Contains(expected, problem, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("student")]
    [InlineData(":s1")]
    [InlineData("student:")]
    [InlineData("Student:s1")]
    [InlineData("student:s 1")]
    [InlineData("student:a:b")]
    [InlineData("student:a#b")]
    public void ObjectRef_RefusesAmbiguousText(string text) => Assert.False(ObjectRef.TryParse(text, out _));

    [Fact]
    public void Relationship_ReadsBackWhatItWrites()
    {
        const string Fact = "group:maths#member@group:cover-staff#member";
        Assert.Equal(Fact, Relationship.Parse(Fact).ToString());
        Assert.Throws<FormatException>(() => Relationship.Parse("group:maths@user:a"));
    }
}

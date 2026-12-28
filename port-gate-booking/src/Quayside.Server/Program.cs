using Quayside.Server;

WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
ServerSettings settings = builder.Configuration.GetSection("Gate").Get<ServerSettings>() ?? new ServerSettings();
await GateServer.Build(builder, settings).RunAsync();
